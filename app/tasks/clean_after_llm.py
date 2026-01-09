# Fourth of the series to analyze emails and job offers
# This script cleans the data and remove duplicates. 
# It will also remove jobs that have at least 5 common words in the job title.

import json
import os
import sys
import unicodedata
import re
import pandas as pd
from rapidfuzz import fuzz, process
from app.config import DATA_CLEAN_1_PATH, DATA_CLEAN_2_PATH, configure_logging

configure_logging()

import logging

# Helper functions

def _safe_str(x):
    """
    Convert None or a value to a safe string representation.

    Args:
        x: Any input.

    Returns:
        str: Non-None string.
    """
    return "" if x is None else str(x)

def fold_ascii(s: str) -> str:
    """
    Normalize a string by lowercasing, expanding accents, and removing diacritics.

    Args:
        s (str): Input text.

    Returns:
        str: ASCII-folded, case-folded normalized string.
    """
    s = s.strip() # strip leading/trailing whitespace
    s = _safe_str(s).casefold()           # Aggressive lowercase conversion with additional 'Straße' -> 'strasse' compared to lower()
    s = unicodedata.normalize("NFKD", s)  # splits accents
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s

# Matches gap/star/colon/underscore/slash/hyphen/parenthesis variants and Binnen-I.
GENDER_MARKER_RE = re.compile(r"""
(?<= [^\W\d_] )                           # preceding char is a letter
(?: 
  # Gap/star/colon/underscore (Student:in, jede*r, Kund_ne)
  \s* [:\*\u00B7_\u2219\u22C5] \s* -? \s* (?: in(?:nen)? | r | ne | n )
| # Slash/Hyphen forms (Student/-in, Kaufmann/-frau, Student-in)
  \s* (?: / | - ) \s* -? \s* (?: in(?:nen)? | mann | frau | n )
| # Parenthetical variants (Mitarbeiter(in), Mitarbeiter/-in)
  \s* \( \s* (?: -? | /-? ) \s* (?: in(?:nen)? | mann | frau ) \s* \)
| # Binnen-I (StudentInnen)
  I (?: nnen? )
)
(?! [^\W\d_] )                            # NOT followed by a letter
""", flags=re.IGNORECASE | re.VERBOSE)

def has_gender_marker(s: str) -> bool:
    """
    Detect whether a job title contains a gender marker (e.g., :in, *in, (in)).

    Args:
        s (str): Job title string.

    Returns:
        bool: Whether a gender marker was detected.
    """
    return bool(GENDER_MARKER_RE.search(s or ""))

def strip_gender_markers(s: str) -> str:
    """
    
    Remove gender-inclusive markers from a job title.

    Args:
        s (str): Input job title.

    Returns:
        str: Title without gender forms.
    
    Examples:
      'Werkstudent:in'      -> 'Werkstudent'
      'Kaufmann/-frau'      -> 'Kaufmann'
      'Mitarbeiter(in)'     -> 'Mitarbeiter'
      'jede*r'              -> 'jede'
      'StudentInnen'        -> 'Student'
    """
    out = GENDER_MARKER_RE.sub("", s or "")
    return re.sub(r"\s+", " ", out).strip()


PAT_TO_REMOVE = re.compile(
    r"\b(m/?w/?d|w/?m/?d|mwd|f/m/d|m/f/d|100%|90%|80%|70%|60%|50%|40%|30%|20%|10%|apply now|jetzt bewerben|h/f|f/h|m/f|(m,f,d)|hf|fh)\b",
    flags=re.I,
)

def norm_text(s: str) -> str:
    """
    Normalize job titles for deduplication by removing boilerplate tokens,
    punctuation, and collapsing whitespace.

    Args:
        s (str): Raw title.

    Returns:
        str: Normalized title.
    """
    s = fold_ascii(s)
    s = PAT_TO_REMOVE.sub(" ", s) # remove useless words/characters
    s = re.sub(r"[^a-z0-9\s]", " ", s) # keep only allowed chars
    s = re.sub(r"\s+", " ", s).strip() # collapse spaces, trim
    return s



ALIASES = {
    "ibm schweiz": "ibm",
    "ibm switzerland": "ibm",
    "f hoffmann la roche": "roche",
    "f. hoffmann-la roche": "roche",
    "hoffmann la roche": "roche",
}

GENERIC_PAT = re.compile(
    r"\b(ag|gmbh)\b",
    flags=re.I,
)
    
def canon_company(s: str) -> str:
    """
    Normalize company names by removing generic suffixes (AG, GmbH) and applying
    known alias mappings.

    Args:
        s (str): Raw company name.

    Returns:
        str: Canonical company name.
    """
    t = fold_ascii(s)
    t = GENERIC_PAT.sub(" ", t)
    return ALIASES.get(t, t)

def dedupe_jobs_fuzzy_clusters(
    df: pd.DataFrame,
    title_col: str = "n_title",
    comp_col: str = "n_comp",
    loc_col: str = "location",
    long_title_words: int = 5,
    thresh_long: int = 90,
    thresh_short: int = 92,
    keep: str = "first",
    scorer=fuzz.token_set_ratio
):
    """
    Deduplicate job postings by clustering similar entries using fuzzy-string
    matching on the job title. The function applies a two-stage strategy:
    (1) long titles are deduplicated globally; 
    (2) short titles are deduplicated within company–location blocks only.
    
    This approach handles cases where:
    - long titles tend to be highly descriptive and globally comparable;
    - short titles (e.g., “Biologist”, “Engineer”) should only be compared when
      the company and location also match, to avoid false positives across
      unrelated employers.

    The function assigns each row to a fuzzy-match cluster, preserves one 
    representative row per cluster according to the ordering rule, and returns
    both the deduplicated dataframe and detailed clustering diagnostics.

    Args:
        df (pd.DataFrame): Input job dataframe.
        title_col (str): Normalized title column.
        comp_col (str): Normalized company column.
        loc_col (str): Location column.
        long_title_words (int): Threshold for treating titles as long.
        thresh_long (int): Fuzzy match threshold for long titles.
        thresh_short (int): Threshold for short titles within company/location blocks.
        keep (str): 'first' or 'last'—which index to preserve.
        scorer: RapidFuzz scorer function.

    Returns:
        tuple:
            deduped_df (pd.DataFrame): Representative rows only.
            clusters (list[dict]): Detailed cluster diagnostics.
    """

    if df.empty:
        return df.copy(), []

    s_title = df[title_col].fillna("")
    s_comp = df[comp_col].fillna("")
    s_loc = df[loc_col].fillna("")
    word_count = s_title.str.split().str.len()

    if keep not in {"first", "last"}:
        raise ValueError("keep must be 'first' or 'last'")

    order = df.index.sort_values()
    if keep == "last":
        order = order[::-1]

    clusters = []
    assigned = {}   # index -> cluster_id
    cluster_id = 0

    def process_block(idx_list, score_cutoff, reason):
        nonlocal cluster_id
        reps = []  # list of (rep_index, cluster_id)
        for i in idx_list:
            ti = s_title.loc[i]
            if not reps:
                reps.append((i, cluster_id))
                assigned[i] = cluster_id
                clusters.append({
                    "cluster_id": cluster_id,
                    "kept_index": i,
                    "rows": [(i, ti, s_comp.loc[i], s_loc.loc[i])],
                    "reason": reason,
                    "scores": []
                })
                cluster_id += 1
                continue

            match = process.extractOne(
                ti,
                [s_title.loc[j] for j, _ in reps],
                scorer=scorer,
                score_cutoff=score_cutoff
            )

            if match:
                _, score, pos = match
                kept_i, cid = reps[pos]
                assigned[i] = cid
                clusters[cid]["rows"].append((i, ti, s_comp.loc[i], s_loc.loc[i]))
                clusters[cid]["scores"].append((i, kept_i, int(score)))
            else:
                reps.append((i, cluster_id))
                assigned[i] = cluster_id
                clusters.append({
                    "cluster_id": cluster_id,
                    "kept_index": i,
                    "rows": [(i, ti, s_comp.loc[i], s_loc.loc[i])],
                    "reason": reason,
                    "scores": []
                })
                cluster_id += 1

    # long titles → global fuzzy dedupe
    long_idx = [i for i in order if word_count.loc[i] >= long_title_words]
    process_block(long_idx, thresh_long, "long_title")

    # short titles → block by (company, location)
    short_idx = [i for i in order if word_count.loc[i] < long_title_words]
    if short_idx:
        short_df = df.loc[short_idx]
        for (_, _), block in short_df.groupby([comp_col, loc_col], sort=False):
            block_order = [i for i in order if i in block.index]
            process_block(block_order, thresh_short, "short_title_same_comp_loc")

    # deduped set = one representative per cluster
    keep_idx = [c["kept_index"] for c in clusters]
    deduped_df = df.loc[keep_idx].copy()

    return deduped_df, clusters


def clean_and_filter_data(df):
    """
    Apply full cleaning pipeline on LLM-output job data:
    - Drop unwanted columns
    - Remove duplicate titles/companies/locations
    - Remove pharma-related titles
    - Strip gender markers
    - Normalize title and company
    - Apply fuzzy deduplication

    Args:
        df (pd.DataFrame): Input cleaned-by-LLM job data.

    Returns:
        tuple:
            deduped (pd.DataFrame),
            duplicates (pd.DataFrame),
            clusters (list),
            row_counts (list[int]): Size after each cleaning step.
    """

    rows = []

    rows.append(df.shape[0])

    df = df.drop(columns=["original_title"], errors="ignore")
    
    duplicates = df[df.duplicated(subset=["title", "company", "location"], keep=False)]

    # Remove duplicates
    df = df.drop_duplicates(subset=["title", "company", "location"])

    rows.append(df.shape[0])

    # Remove entries where title is: "unkwown"
    df = df[ df["title"].notna() & df["title"].str.strip().str.casefold().ne("unknown") ]

    rows.append(df.shape[0])

    # Remove the gender mark entirely
    df['title_no_gender'] = df['title'].map(strip_gender_markers)

    # Normalize the text
    df['n_title'] = df['title_no_gender'].map(norm_text, na_action="ignore")

    # Drop anything with pharma
    # drop jobs that contain the following words in the title
    words_to_drop = [
        "pharmacie",
        "pharmaassistent",
        "pharma-assistent",
        "pharmaassistentin",
        "pharmamitarbeiter",
        "apothek",
        "apotheke", 
        "apotheker", 
        "apothekerin", 
        "drogist", 
        "drogistin", 
        "chemiker",
        "unknown",
        ]
    
    to_drop = "|".join(words_to_drop)
 
    df = df[df["title"].str.contains(to_drop, case=False, na=False) == False].copy()

    rows.append(df.shape[0])

    # Clean the company column
    df['n_comp'] = df['company'].map(canon_company, na_action="ignore")

    # Fuzzy dedupe
    deduped, clusters = dedupe_jobs_fuzzy_clusters(df)

    rows.append(deduped.shape[0])
    
    return deduped, duplicates, clusters, rows
    
def see_fuzzy_dedupe(clusters):
  """
    Print debug output for fuzzy deduplication clusters.

    Args:
        clusters (list): Clustering diagnostics.

    Returns:
        None
    """
  for c in clusters:
    if len(c["rows"]) > 1:  # only show real duplicates
        print(f"\nCluster {c['cluster_id']} ({c['reason']}): kept index {c['kept_index']}")
        for row in c["rows"]:
            idx, title, comp, loc = row
            print(f"  {idx}: {title} | {comp} | {loc}")
        for (i, j, score) in c["scores"]:
            print(f"    similarity({i} vs {j}) = {score}")    

def clean_job_listings(input_file_path, output_json_file_path):
    """
    Load LLM-processed job listings, apply the full cleaning and deduplication
    pipeline, and write the cleaned results to a JSON file.

    This function:
        - loads the intermediate JSON produced by the LLM extraction step,
        - removes exact duplicates,
        - filters invalid or pharma-related job titles,
        - strips gender markers and normalizes text,
        - canonicalizes company names,
        - performs fuzzy deduplication to collapse near-identical job listings,
        - writes the cleaned, deduplicated listings to the output file.

    Args:
        input_file_path (str): Path to the JSON file with raw LLM-cleaned job listings.
        output_json_file_path (str): Path where the cleaned JSON output will be saved.

    Returns:
        None

    Raises:
        OSError: If reading or writing JSON files fails.
        ValueError: If the input data is malformed.
    """
    df = pd.read_json(input_file_path, convert_dates=False)
    if df.empty:
        with open(output_json_file_path, "w") as f:
            json.dump([], f, indent=4, ensure_ascii=False)
        logging.info("No new job found.")
        return
    final_df, _, _, rows = clean_and_filter_data(df)

    data = final_df.to_dict(orient="records")
    with open(output_json_file_path, "w") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    logging.info(f"{rows[0] - rows[-1]} were removed.")
    logging.info(f"{final_df.shape[0]} cleaned job listings saved")

if __name__ == "__main__":
    logging.info(f"Starting {os.path.basename(__file__)}")
    try:
        clean_job_listings(DATA_CLEAN_1_PATH,  DATA_CLEAN_2_PATH)
    except Exception as e:
        logging.critical(f"There was an error in {os.path.basename(__file__)}", exc_info=True)
        sys.exit(1)