# Second of the series to analyze emails and job offers
# Retrieve new job-related emails since the last state (historyID),
# parse them to get links and job titles (different rules depending on the provider)
# and save them to a json file job_listings.json. 

import os
import base64
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import json
from bs4 import BeautifulSoup
from email.utils import parsedate_to_datetime
from datetime import timezone
import quopri
from urlextract import URLExtract
import html
from app.config import DATA_PATH, TOKEN_PATH, SCOPES, configure_logging

configure_logging()

import logging

# Hide the “file_cache is only supported…” INFO message
logging.getLogger('oauth2client').setLevel(logging.WARNING)
logging.getLogger('googleapiclient.discovery_cache').setLevel(logging.WARNING)


exclude_texts_details = {
        "jobs.ch": {
            "Show further jobs", 
            "Unsubscribe", 
            "e-mail settings", 
            "Contact us", 
            "deaktivieren",
            "Jetzt Löhne vergleichen",
            "Benachrichtigungseinstellungen",
            "E-Mail-Einstellungen",
            "Kontaktiere uns",
            "See new jobs",
            "Edit Job Alert",
            "Discover Salaries",
            "Show all job recommendations"
            },
        "jobscout24": {
            "Show latest search results", 
            "unsubscribe here", 
            "adjust","search request",
            "www.jobscout24.ch", 
            "www.jobscout24.ch", 
            "Unsubscribe"},
        "jobwinner": {
            "Alle Jobs anzeigen", 
            "Suchaufträge verwalten", 
            "abmelden",
            "info@jobwinner.ch", 
            "Unsubscribe"},
        "indeed": {
            "View all jobs", 
            "since yesterday", 
            "for last 7 days",
            "Edit this job alert", 
            "Indeed Terms of Service", 
            "Privacy Policy", 
            "Unsubscribe",
            "Terms", 
            "Help Center", 
            "Manage email settings", 
            "Unsubscribe from this email",
            "Resume",
            "Edit"},
        "myjob": {
            "Registriere dich jetzt für dein persönliches Bewerber-Cockpit!",
            "Wege zur digitalen Transformation",
            "Mehr",
            "Ratgeber",
            "Bewerber-Cockpit",
            "Jobabo abmelden",
            "Suchkriterien entfernen",
            "Alle Inserate zu dieser Suche"},
        "jobbasel": {
            "Registriere dich",
            "Wege zur digitalen Transformation",
            "Mehr",
            "Ratgeber",
            "Bewerber-Cockpit",
            "Jobabo abmelden",
            "Suchkriterien entfernen"},
        "roche": {
            "Apply Now", 
            "opportunities@careeralerts.roche.com", 
            "unsubscribe"},
        "jobagent": {
            "x28 AG",
            "jobagent.ch",
            "jobagent"},
        "jobted": {
            "See all the new jobs for", 
            "Do you want to find a new job right away", 
            "Terms of Service",
            "Privacy Policy", 
            "click here"},
}

def get_credentials():
    """
    Load Gmail API credentials and construct a Gmail API service client.

    Returns:
        googleapiclient.discovery.Resource: Authenticated Gmail service object.

    Raises:
        google.auth.exceptions.GoogleAuthError: If credentials are invalid.
    """
    creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    service = build("gmail", "v1", credentials=creds)
    return service

def get_user_email(service):
    """
    Retrieve the authenticated user's email address.

    Args:
        service: Gmail API service instance.

    Returns:
        str: User's email address.
    """
    email = service.users().getProfile(userId="me").execute()["emailAddress"]
    return email

def list_messages(service):
    """
    Retrieve unread job-related emails based on a predefined Gmail search query.

    Args:
        service: Gmail API service instance.

    Returns:
        list[str]: Message IDs matching the query.
    """
    all_ids = []

    query = 'in:inbox is:unread subject:(job OR jobs OR jobabo OR jobwinner OR stellen OR stellenangebote)' # will also match "job-abo"

    page_token = None # To go to next pages if necessary

    while True:

        args = {"userId": "me", "q": query, "maxResults": 500}
        if page_token:
            args["pageToken"] = page_token

        try:

            # Get all unread emails in the inbox which are job related
            resp = service.users().messages().list(**args).execute()

        except HttpError as e:
            logging.error(f"Gmail API error listing messages: {e}")
            # Decide whether to retry, exit, or skip:
            break

        messages = resp.get("messages", [])
        if not messages:
            break

        all_ids.extend(m["id"] for m in messages)
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    if not all_ids:
        logging.info("No new matching emails found.")
        return []

    logging.info(f"{len(all_ids)} messages processed")

    return all_ids  # Only return the ID, not the full dictionary

def delete_messages(service, messages):
    """
    Move specified Gmail message IDs to the Trash.

    Args:
        service: Gmail API service instance.
        messages (list[str]): Gmail message IDs.

    Returns:
        None
    """
    for msg in messages:
        service.users().messages().trash(
            userId='me',
            id=msg,
            ).execute()
    logging.info(f'{len(messages)} messages deleted.')

def get_message(service, message_id):
    """
    Fetch a Gmail message in 'full' format.

    Args:
        service: Gmail API service instance.
        message_id (str): ID of the Gmail message.

    Returns:
        dict: Gmail API message payload.
    """
    message = service.users().messages().get(userId="me", id=message_id, format="full").execute()
    return message

def get_raw_message(service, message_id):
    """
    Fetch a Gmail message in 'raw' format and decode it to text.

    Args:
        service: Gmail API service instance.
        message_id (str): Gmail message ID.

    Returns:
        str: Decoded raw email text.
    """
    message = service.users().messages().get(userId="me", id=message_id, format="raw").execute()
    return base64.urlsafe_b64decode(message["raw"]).decode(errors="ignore")

def extract_email_info(message):
    """
    Extract sender, subject, and timestamp from a Gmail API message object.

    Args:
        message (dict): Gmail message payload.

    Returns:
        dict: {from, subject, date}
    """
    headers = message["payload"]["headers"]

    subject = next((h["value"] for h in headers if h["name"] == "Subject"), "No Subject")
    sender = next((h["value"] for h in headers if h["name"] == "From"), "Unknown Sender")
    date = next((h["value"] for h in headers if h["name"] == "Date"), "Unknown Date")
    dt = parsedate_to_datetime(date)
    dt = dt.astimezone(timezone.utc)
    dt = dt.isoformat()

    return {"from": sender, "subject": subject, "date": dt}

def extract_html_body(message):
    """
    Extract the HTML body from a Gmail message, falling back to plain text if necessary.

    Args:
        message (dict): Gmail message payload.

    Returns:
        str: HTML or text content.
    """
    def decode_body(data):
        """Safely decode base64 email content."""
        return base64.urlsafe_b64decode(data).decode(errors="ignore")

    def find_html(part):
        """Recursive function to find HTML content in MIME parts."""
        if part.get("mimeType") == "text/html" and "data" in part.get("body", {}):
            return decode_body(part["body"]["data"])
        if "parts" in part:  # If email has nested parts, search recursively
            for sub_part in part["parts"]:
                html_body = find_html(sub_part)
                if html_body:
                    return html_body
        return None

    # Try extracting HTML content
    html_content = find_html(message["payload"])

    # Fallback: If no HTML found, check if body exists directly
    if not html_content and "body" in message["payload"]:
        body_data = message["payload"]["body"].get("data")
        if body_data:
            html_content = decode_body(body_data)

    return html_content or ""

def parse_prospective(service, message_id, email_info):
    """
    Parse job listings from job alert emails (with prospective in provider).

    Args:
        service: Gmail API connection.
        message_id (str): Message to parse.
        email_info (dict): Basic metadata extracted from the email.

    Returns:
        list[dict]: Extracted job entries with title, link, provider, and date.
    """
    job_data = []
    
    if "prospective" in email_info["from"].lower() and not ("spital_basel" in email_info["subject"].lower()): # Those are be unibas jobs
        
        raw_email = get_raw_message(service, message_id)
    
        text = quopri.decodestring(raw_email.encode()).decode("utf-8", "replace")
        text = html.unescape(text)
        
        extractor = URLExtract()
        links = [u for u in extractor.find_urls(text) if "offene-stellen" in u]

        lines = [ln.strip() for ln in text.splitlines()]

        for link in links:
            label = ""
            # find the line where this link appears
            for i, line in enumerate(lines):
                if link in line:
                    # look at the previous non-empty line for label
                    if i > 0:
                        prev = lines[i - 1]
                        if prev and not any(u in prev for u in links):
                            label = prev
                 # fallback: if link shares line with text
                    if not label:
                        before = line.split(link)[0].strip(" -–:|")
                        if before:
                            label = before
                    break
            job_link = link
            job_title = f"{label} Unibas Basel"
            
            job_data.append({
                    "provider": email_info["from"],
                    "message_id": message_id,
                    "title": job_title,
                    "link": job_link,
                    "date": email_info["date"]
                    })
        
    else: # Those are universitatspital jobs 
        message = get_message(service, message_id)
        email_html = extract_html_body(message)

        soup = BeautifulSoup(email_html, "html.parser")

        for link in soup.find_all("a", href=True):
            job_title = link.get_text(strip=True)
            job_link = link["href"]
       
            if "offene-stellen" in job_link:
                job_data.append({
                    "provider": email_info["from"],
                    "message_id": message_id,
                    "title": job_title,
                    "link": job_link,
                    "date": email_info["date"]
                     })
    return job_data

def parse_emails(service, message_id, email_info):
    """
    Parse job alerts from non-Prospective providers with provider-specific extraction rules.

    Args:
        service: Gmail API connection.
        message_id (str): Message ID.
        email_info (dict): Sender, subject, and timestamp.

    Returns:
        list[dict]: Extracted job listings.
    """

    job_data = []
    message = get_message(service, message_id)
    email_html = extract_html_body(message)
    provider = email_info["from"]
    date = email_info["date"]
    soup = BeautifulSoup(email_html, "html.parser")
    user_address = get_user_email(service)

    # Identify which exclusion‐list applies to this message
    exclusion_set = None
    for prov_key, excluded_phrases in exclude_texts_details.items():
        if prov_key in provider.lower():
            exclusion_set = excluded_phrases
            break


    for link in soup.find_all("a", href=True):
        job_title = link.get_text(strip=True)
        job_link = link["href"]

        # Skip links with no visible text
        if not job_title:  
            continue

        # Keep rules separated for each provider for easier debugging

        if "jobs.ch" in provider.lower():
            if user_address in job_title:
                continue
            
            if link:
                p1 = link.find_parent("p")
                if p1:
                    p2 = p1.find_next_sibling("p")
                    if p2:
                        company_and_location = p2.get_text(strip=True)
                        job_title = f"{job_title} {company_and_location}"
 
        if "jobbasel" in provider.lower() or "myjob" in provider.lower():

            row = link.find_parent("tr")

            tds = row.find_all("td")

            if len(tds)>2:
                company = tds[1].get_text(strip=True) 
                location = tds[2].get_text(strip=True) 

                job_title = f"{job_title} {company} {location}"

        # jobchannel job links always contain the word ResultItem
        if "jobchannel" in provider.lower():
            if "ResultItem" not in job_link:
                continue

         # Add Roche in job title if the message is from Roche
        if "roche" in provider.lower():
            job_title = job_title + " Roche"

        if "jobscout24" in provider.lower():

            parent_tr = link.find_parent("tr")

            next_tr = parent_tr.find_next_sibling("tr")

            if next_tr:
                company_location = next_tr.get_text(strip=True) 


                job_title = f"{job_title} {company_location}"

        if exclusion_set:
            for phrase in exclusion_set:
                if phrase.lower() in job_title.lower():
                    break
            else: 
                job_data.append({
                    "provider": provider,
                    "message_id": message_id,
                    "title": job_title,
                    "link": job_link,
                    "date": date
                    })
        
            continue

        # Append the job if there was no exclusion set
        job_data.append({
            "provider": provider,
            "message_id": message_id,
            "title": job_title,
            "link": job_link,
            "date": date
                    })

    if "indeed" in provider.lower(): # Because they are doubled for indeed
        job_data = job_data[0::2]
 
    for job in job_data:
        logging.debug(job["title"])

    return job_data

def extract_job_listings_from_email(service, message_id):

    """
    Dispatch function to parse a job alert email depending on its provider.

    Args:
        service: Gmail API service instance.
        message_id (str): Gmail message ID.

    Returns:
        list[dict]: Parsed job entries from that email.
    """

    message = get_message(service, message_id)
    email_info = extract_email_info(message)

    provider = email_info["from"]
    message_date = email_info["date"]
    message_subject = email_info["subject"]

    logging.debug(f'Extracting info from {provider} dated {message_date} with header {message_subject}')

    if "prospective" in provider:
        job_data = parse_prospective(service, message_id, email_info)
    else:
        job_data = parse_emails(service, message_id, email_info)
    logging.info(f"{len(job_data)} jobs found.")
    return job_data

def fetch_all_listings():
    """
    Fetch, parse, and aggregate all new job listings from unread emails.

    Returns:
        list[dict]: Flattened list of extracted job entries.
    """
    service = get_credentials()
    messages = list_messages(service)
    full_list = []
    to_trash = []
    for message_id in messages:
        try:
            listing = extract_job_listings_from_email(service, message_id)
            full_list += listing
            to_trash.append(message_id)
        except Exception as e:
            logging.error(f"Failed to parse {message_id}: {e}")
    delete_messages(service, to_trash)
    return full_list


def fetch_and_save(output_path):
    """
    Fetch all new job listings from Gmail and write them to a JSON file.

    This function retrieves unread job-related emails, parses them using
    provider-specific rules, formats them as job listing entries, and writes the
    aggregated results to the specified output file.

    Args:
        output_path (str): Destination path where the extracted job listings
            will be saved as a JSON file.

    Returns:
        None

    Raises:
        OSError: If writing to the output file fails.
        googleapiclient.errors.HttpError: If Gmail API requests fail.
    """
    logging.info("Fetching job listings...")
    listings = fetch_all_listings()
    with open(output_path, "w") as f:
        json.dump(listings, f, indent=4)
    logging.info(f" {len(listings)} job listings fetched and stored successfully.")

if __name__ == "__main__":
    logging.info(f"Starting {os.path.basename(__file__)}")
    fetch_and_save(DATA_PATH)

