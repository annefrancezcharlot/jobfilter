# Fifth of the series to analyze emails and job offers
# This script compares the current jobs offers to those stored in 
# the history file and remove duplicates. 

import pandas as pd
import json 
import os
import sys
from datetime import datetime
import app.tasks.clean_after_llm as cl
from rapidfuzz import fuzz, process
from app.config import HISTORY_PATH, DATA_CLEAN_2_PATH, DATA_CLEAN_3_PATH, LOG_DIR, configure_logging

configure_logging()

import logging


def read_json_into_df(file):
    """
    Load a JSON file into a pandas DataFrame.

    Args:
        file (str): Path to JSON file.

    Returns:
        pd.DataFrame: Parsed DataFrame or empty df if invalid.
    """
    try:
        df = pd.read_json(file, convert_dates=False)
        return df
    except (FileNotFoundError, ValueError):
        return pd.DataFrame()
    

def prepare_norm_cols(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add normalized title/company columns if missing.

    Args:
        df (pd.DataFrame): Input DataFrame.

    Returns:
        pd.DataFrame: DataFrame with added 'title_no_gender', 'n_title', 'n_comp'.
    """
    if "title_no_gender" not in df.columns:
        df["title_no_gender"] = df["title"].map(cl.strip_gender_markers)
    if "n_title" not in df.columns:
        df["n_title"] = df["title_no_gender"].map(cl.norm_text, na_action="ignore")
    if "n_comp" not in df.columns:
        df["n_comp"] = df["company"].map(cl.canon_company, na_action="ignore")
    return df


def import_history(history_path: str) -> pd.DataFrame:
    """
    Load the history JSON file into a DataFrame and normalize its text fields.

    Args:
        history_path (str): Path to the JSON file storing historical job
            listings.

    Returns:
        pandas.DataFrame: A DataFrame containing the normalized historical data,
        or an empty DataFrame if the file is missing, empty, or invalid.
    """
    try:
        df = pd.read_json(history_path, convert_dates=False)
    except (FileNotFoundError, ValueError):
        return pd.DataFrame()
    if df.empty:
        return df
    
    return prepare_norm_cols(df)
    
def cross_dedupe_against_history(
    curr_df: pd.DataFrame,
    hist_df: pd.DataFrame,
    title_col: str = "n_title",
    comp_col: str = "n_comp",
    loc_col: str = "location",
    long_title_words: int = 5,
    thresh_long: int = 90,
    thresh_short: int = 92,
    scorer=fuzz.token_set_ratio
):
    """
    Identify job listings from the current run that already appear in history
    using fuzzy matching rules.

    Matching rules:
        - Long titles: compare across all history
        - Short titles: compare only within same company-location group

    Args:
        curr_df (pd.DataFrame): Current job listings.
        hist_df (pd.DataFrame): Historical job listings.
        title_col (str): Normalized title column.
        comp_col (str): Normalized company column.
        loc_col (str): Location column.
        long_title_words (int): Word count threshold.
        thresh_long (int): Similarity threshold for long-title matching.
        thresh_short (int): Threshold for short titles.
        scorer: RapidFuzz scoring function.

    Returns:
        tuple:
            new_curr_df (pd.DataFrame): Jobs not matched against history.
            cross_map (pd.DataFrame): Detailed mapping of matches.
            removed_count (int): Number of jobs filtered out.
    """
    if curr_df.empty or hist_df.empty:
        cols = ["curr_index","hist_index","reason","sim_score",
                "curr_title","hist_title",comp_col,loc_col]
        return curr_df.copy(), pd.DataFrame(columns=cols), 0

    curr = prepare_norm_cols(curr_df.copy())
    hist = prepare_norm_cols(hist_df.copy())

    s_ctitle = curr[title_col].fillna("")
    s_ccomp  = curr[comp_col].fillna("")
    s_cloc   = curr[loc_col].fillna("")
    s_htitle = hist[title_col].fillna("")
    s_hcomp  = hist[comp_col].fillna("")
    s_hloc   = hist[loc_col].fillna("")

    curr_wc = s_ctitle.str.split().str.len()
    hist_wc = s_htitle.str.split().str.len()

    mappings = []
    matched_curr = set()

    # Pre-split history into long & short
    hist_long_idx = hist_wc[hist_wc >= long_title_words].index.tolist()
    hist_short_df = hist.loc[hist_wc < long_title_words]

    # Pre-build groups for short-title matching
    hist_blocks = {}  # (comp, loc) → block_df
    for (c, l), block in hist_short_df.groupby([comp_col, loc_col]):
        hist_blocks[(str(c), str(l))] = block

    for i in curr.index:
        title_i = s_ctitle.loc[i]
        comp_i  = str(s_ccomp.loc[i])
        loc_i   = str(s_cloc.loc[i])

        
        # LONG TITLES  → compare only with long titles in history
        if curr_wc.loc[i] >= long_title_words:

            if not hist_long_idx:
                continue  # no long history titles → no match possible

            long_hist_titles  = s_htitle.loc[hist_long_idx].tolist()
            long_hist_indices = hist_long_idx

            match = process.extractOne(
                title_i,
                long_hist_titles,
                scorer=scorer,
                score_cutoff=thresh_long
            )
            if match:
                _, score, pos = match
                j = long_hist_indices[pos]
                mappings.append({
                    "curr_index": i,
                    "hist_index": j,
                    "reason": "long_title",
                    "sim_score": int(score),
                    "curr_title": title_i,
                    "hist_title": s_htitle.loc[j],
                    comp_col: comp_i,
                    loc_col: loc_i,
                })
                matched_curr.add(i)

            continue  # long titles do not fall through to short logic

        # SHORT TITLES → compare only within same (company, location)
        key = (comp_i, loc_i)

        if key in hist_blocks:
            block = hist_blocks[key]
            titles_list = block[title_col].fillna("").tolist()
            idx_list = block.index.tolist()

            match = process.extractOne(
                title_i,
                titles_list,
                scorer=scorer,
                score_cutoff=thresh_short
            )

            if match:
                _, score, pos = match
                j = idx_list[pos]

                mappings.append({
                    "curr_index": i,
                    "hist_index": j,
                    "reason": "short_title_same_comp_loc",
                    "sim_score": int(score),
                    "curr_title": title_i,
                    "hist_title": s_htitle.loc[j],
                    comp_col: comp_i,
                    loc_col: loc_i,
                })
                matched_curr.add(i)


    # Build output results
    cross_map = pd.DataFrame(
        mappings,
        columns=[
            "curr_index","hist_index","reason","sim_score",
            "curr_title","hist_title",comp_col,loc_col
        ]
    ).sort_values(["sim_score"], ascending=False).reset_index(drop=True)
    

    new_curr_df = curr_df.loc[[i for i in curr_df.index if i not in matched_curr]].copy()
    removed_count = curr_df.shape[0] - new_curr_df.shape[0]
    return new_curr_df, cross_map, removed_count

def see_cross_dupes(cross_map: pd.DataFrame, curr_df: pd.DataFrame, hist_df: pd.DataFrame,
                    comp_col: str = "n_comp", loc_col: str = "location"):
    """
    Pretty-print matched pairs between current and historical data.

    Args:
        cross_map (pd.DataFrame): Match diagnostics.
        curr_df (pd.DataFrame): Current job listings.
        hist_df (pd.DataFrame): Historical job listings.

    Returns:
        None
    """
    if cross_map.empty:
        print("No overlaps with history.")
        return
    for _, row in cross_map.iterrows():
        ci, hi = row["curr_index"], row["hist_index"]
        print(f"\n{row['reason']} | score={row['sim_score']}")
        print(f"  CURR[{ci}] {row['curr_title']} | {curr_df.at[ci, comp_col]} | {curr_df.at[ci, loc_col]}")
        print(f"  HIST[{hi}] {row['hist_title']} | {hist_df.at[hi, comp_col]} | {hist_df.at[hi, loc_col]}")

def write_cross_dupes(cross_map: pd.DataFrame, curr_df: pd.DataFrame, hist_df: pd.DataFrame,
                      out_file: str, comp_col: str = "n_comp", loc_col: str = "location"):
    """
    Save cross-run duplicate matches to a CSV file.

    Args:
        cross_map (pd.DataFrame): Match results.
        curr_df (pd.DataFrame): Current listings.
        hist_df (pd.DataFrame): Historical listings.
        out_file (str): Destination CSV path.

    Returns:
        str: Output file path.
    """
    if cross_map.empty:
        pd.DataFrame().to_csv(out_file, index=False)
        return out_file

    records = []
    for _, row in cross_map.iterrows():
        ci, hi = row["curr_index"], row["hist_index"]
        records.append({
            "reason": row["reason"],
            "score": int(row["sim_score"]),
            "curr_index": ci,
            "curr_title": row["curr_title"],
            "curr_company": curr_df.at[ci, comp_col] if ci in curr_df.index else "",
            "curr_location": curr_df.at[ci, loc_col] if ci in curr_df.index else "",
            "hist_index": hi,
            "hist_title": row["hist_title"],
            "hist_company": hist_df.at[hi, comp_col] if hi in hist_df.index else "",
            "hist_location": hist_df.at[hi, loc_col] if hi in hist_df.index else "",
        })

    pd.DataFrame(records).to_csv(out_file, index=False)
    return out_file

def filter_offers(history_file, input_file, output_file):

    """
    Filter current cleaned job listings by removing entries already present in history.

    Steps:
        - Load history and current listings
        - Fuzzy-match current against history
        - Remove matched rows
        - Log and write remaining new job offers

    Args:
        history_file (str): Path to historical listings JSON.
        input_file (str): Path to cleaned job listings from this run.
        output_file (str): Path to store unmatched (new) listings.

    Returns:
        None
    """
    df_current = read_json_into_df(input_file)
    df_history = import_history(history_file)
    
  
    new_current_df, cross_map, rows_removed = cross_dedupe_against_history(df_current, df_history)
    write_cross_dupes(cross_map, df_current, df_history, f"{LOG_DIR}/cross_dupes_{datetime.now():%Y%m%d_%H%M%S}.csv")
    logging.info(f"Removed {rows_removed} job offers already in history.")

  
    with open(output_file, "w") as file:
        json.dump(new_current_df.to_dict(orient="records"), file, indent=4, ensure_ascii=False)
        logging.info("Data successfully filtered.")
        logging.info(f"{new_current_df.shape[0]} new job offers.")



if __name__ == "__main__":
    logging.info(f"Starting {os.path.basename(__file__)}")
    try:
        filter_offers(HISTORY_PATH, DATA_CLEAN_2_PATH, DATA_CLEAN_3_PATH)
    except Exception as e:
        logging.critical(f"There was an error in {os.path.basename(__file__)}", exc_info=True)
        sys.exit(1)
    