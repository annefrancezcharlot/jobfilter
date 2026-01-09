# First of the series of scripts to analyze emails and job offers
# This script will authorize the user to access Google APIs

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
import sys
import os
from app.config import CREDENTIALS_PATH, TOKEN_PATH, SCOPES, configure_logging

configure_logging()

import logging


# Hide the “file_cache is only supported…” INFO message
logging.getLogger('oauth2client').setLevel(logging.WARNING)
logging.getLogger('googleapiclient.discovery_cache').setLevel(logging.WARNING)


def authorize_google():
    """
    Run the OAuth2 authorization flow for Google APIs and store valid credentials.

    This function checks for an existing token file, validates it, and only
    launches the InstalledAppFlow if required. It writes the resulting refreshed
    or new credentials to the token path.

    Returns:
        None

    Raises:
        google.auth.exceptions.GoogleAuthError: If authorization fails.
        OSError: If reading or writing credential files fails.
    """
    logging.info('Initializing authorization')
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        if creds.valid:
            logging.info("Credentials are valid. No reauthorization needed.")
            return
    logging.info("No valid credentials found. Running OAuth flow...")
    flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
    creds = flow.run_local_server(port=0)

    with open(TOKEN_PATH, "w") as token:
        token.write(creds.to_json())

    logging.info("Authorization complete. Credentials saved.")

if __name__ == "__main__":
    logging.info(f"Starting {os.path.basename(__file__)}")
    try:
        authorize_google()
    except Exception as e:
        logging.critical(f"There was an error in {os.path.basename(__file__)}", exc_info=True)
        sys.exit(1)