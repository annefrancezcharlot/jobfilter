# Third of the series to analyze emails and job offers
# USe LLM to process the messy original job title that also contains company, location
# and type of employment. The LLM splits those information which are then store in a json.
# Input file: job_listings.json
# Ouput_file: job_listings_llm.json

from openai import OpenAI
import json
from dotenv import load_dotenv
import os
import sys


from app.config import DATA_PATH, DATA_CLEAN_1_PATH, DOTENV_PATH, configure_logging

configure_logging()

import logging

load_dotenv(dotenv_path=DOTENV_PATH)
API_KEY = os.getenv("API_KEY")

client = OpenAI(
  api_key=API_KEY)

def extract_job_info_batch(raw_titles):
    """
    Use an LLM to extract structured job information from a raw job title string.

    Args:
        text (str): Raw, provider-specific job title text containing company, location,
            and employment type metadata.

    Returns:
        dict: {
            "title": str,
            "company": str,
            "location": str,
            "type": str
        }

    Raises:
        ValueError: If the LLM output cannot be parsed as valid JSON.
    """
   
    prompt = """
You are a highly precise extractor of structured job-offer information.

You will receive as input a JSON array of objects. 
Each object has:
  - "id": a stable integer identifier
  - "original_title": raw job-offer text (may contain the job title, employer, location, type/percentage, etc.)

FFor EACH input item, extract and normalize the following fields:
  - "title"
  - "company"
  - "location"
  - "type"

Return ONLY a JSON array of objects. Each object MUST contain:
  - the SAME "id" value as the corresponding input item
  - the extracted fields: "title", "company", "location", "type"

Additional constraints:
  - The output array may appear in any order, but each "id" must be correct.
  - The number of output objects must match the number of input items.
  - Do NOT add, drop, merge, reorder, or modify items.
  - Do NOT include any other keys, explanations, or comments.

If a field cannot be determined, return the literal string "unknown".

======================================================================
TITLE NORMALIZATION RULES
======================================================================
Goal: keep the full, meaningful professional title, domain, and qualifiers,
without altering meaning.

Conservative cleanup:
  - Keep full role + domain phrases:
      "Data Scientist in Preclinical CMC"
      "Bioinformatician (Oncology)"
      "QA Engineer – Sterile Manufacturing"
  - Preserve meaningful parentheses and domain qualifiers:
      "(Oncology)", "(pCMC)", "(Preclinical Safety)", "GMP"
  - Move percentage information (e.g., "80–100%") into the "type" field.
  - Do not insert, remove, or rephrase concepts. No synonym invention.
  - Normalize spacing and punctuation; collapse multiple spaces.
  - Use Title Case for general words but preserve exact casing for:
        C++, C#, .NET, AWS, GCP, Azure, R&D, NLP.
  - Normalize framework/hyphenation:
        Frontend/Front-end → "Frontend"
        Backend/Back-end   → "Backend"

Gender-marked variants:
  - When both full forms appear ("Assistent / Assistentin", "Assistenten oder Assistentinnen"),
    return the neutral base form "Assistent".
  - Do NOT return the feminine form when paired with the masculine stem.

Do not include company names or locations inside the title.

======================================================================
LOCATION NORMALIZATION RULES
======================================================================
Return ONLY the city/town name, including proper diacritics.
Strip postal codes, abbreviations, regions, cantons, and countries.

Normalize:
  Zürich/Zuerich/Zurich → "Zürich"
  Genève/Genf/Geneva → "Genève"
  Basel/Bâle/Basel-Stadt → "Basel"
  Bern/Berne → "Bern"
  St. Gallen/Sankt Gallen → "St. Gallen"
  Lugano/Lugàn → "Lugano"

Remote / Hybrid:
  - If only "Remote" or "Home Office" appears, set "location": "remote".
  - If "Hybrid in <city>" appears, set "location" to <city>.

If only a canton or region appears (e.g., "ZH", "Vaud") and no city is given,
set "location" to that region.

Do NOT invent cities. If nothing clear appears, use "unknown".

Output MUST be a single string, not a list.

======================================================================
COMPANY NORMALIZATION RULES
======================================================================
General:
  - Remove legal suffixes (AG, GmbH, SA, Sàrl, Inc.) when unambiguous.
  - Do not fabricate or guess company names.
  - Use only tokens present in the text.

Special rule:
  - For institutional employers whose name intrinsically contains the city,
    KEEP the city name inside the company string. Examples:
        "Kantonspolizei Zürich"
        "Universitätsspital Basel", "Unispital Basel"
    In these cases, city name *must* remain part of "company".

For all other employers:
  - Remove city name from "company" (city belongs only in "location").

If the company cannot be identified, return "unknown".

======================================================================
TYPE EXTRACTION
======================================================================
Extract the employment percentage exactly as written in the offer (e.g., "80–100%", "60%").
If no percentage or type is specified, return "unknown".


INPUT:
{jsoninput}

""".format(jsoninput=raw_titles)

    completion = client.chat.completions.create(
        model="gpt-4o-mini",
        store=True,
        messages=[
        {"role": "system", "content": "You are an assistant that extracts structured data from emails."},
        {"role": "user", "content": prompt}
        ],
        temperature=0,
    )    
    json_str = completion.choices[0].message.content
    
    try:
      return json.loads(json_str)
    except json.JSONDecodeError:
      logging.debug("There was a problem with the batch. No valid JSON received.")
      return None
    except UnicodeDecodeError:
      logging.debug("Data do not contain UTF encoded data-")
      return None

  

def extract_job_info_from_email(input_file, output_file):
    """
    Process all raw job entries and apply LLM-based structured extraction.

    Args:
        input_file (str): Path to the raw job listings file.
        output_file (str): Path to write the structured job listings.

    Returns:
        None
    """
    
    with open(input_file, "r") as f:
        email_data = json.load(f)

    if not email_data:
        return None

    logging.info(f"{len(email_data)} sent to llm.")
    for i, email in enumerate(email_data):
        email["id"] = i
        
    raw_titles = [{"id": email["id"], "original_title": email["title"]} for email in email_data]

    
    llm_titles_results = []
    i = 0
    max_nb = len(raw_titles)

    while i < max_nb:
        successful = False
        tries = 0

        if i + 50 < max_nb:
            email_data_batch = raw_titles[i:i+50]
        else:
            email_data_batch = raw_titles[i:max_nb]

        logging.debug(f"Sending batch {email_data_batch[0]['id']}-{email_data_batch[-1]['id']}.")

        while not successful and tries < 5:
            llm_titles = extract_job_info_batch(email_data_batch)
            tries += 1
            if not llm_titles: 
                continue
            
            if len(llm_titles) != len(email_data_batch):
                continue

            if {x["id"] for x in llm_titles} != {x["id"] for x in email_data_batch}:
                continue

            llm_titles_results.extend(llm_titles)
            successful = True
            i += len(email_data_batch)

        if not successful:
            logging.critical(f"Batch {email_data_batch[0]['id']}-{email_data_batch[-1]['id']} failed after 5 attempts.")
            return False

    llm_titles_per_id = {title["id"]: title for title in llm_titles_results}

    for email in email_data:
        email["original_title"] = email.pop("title", None)
        if email["id"] not in llm_titles_per_id:
            logging.critical(f"Title id for not found after llm")
            continue
        llm_info = llm_titles_per_id[email["id"]].copy()
        llm_info.pop("id", None)
        email.update(llm_info)
        email.pop("id", None)

    with open(output_file, "w") as f:
        json.dump(email_data, f, indent=4)

    return True

if __name__ == "__main__":
    logging.info(f"Starting {os.path.basename(__file__)}")
    logging.info("Starting the job information extraction process...")
    try:
      success = extract_job_info_from_email(DATA_PATH, DATA_CLEAN_1_PATH)
    except Exception as e:
        logging.critical(f"There was an error in {os.path.basename(__file__)}", exc_info=True)
        sys.exit(1)
    if success == None:
        logging.info("No new job offers to process.")
    elif success == False:
        logging.info("There was an error with the llm processing.")
    else:
        logging.info("Job information extraction process completed.")
    
 