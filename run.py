from app import create_app
from app.config import SCOPES, CAL_ID, TOKEN_PATH
import os
import sys
import subprocess
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

"""
CURR_DIR = Path(__file__).resolve().parent
APP_DIR = CURR_DIR / "app"
CREDENTIALS_PATH = APP_DIR / "credentials" / "credentials.json"
TOKEN_PATH = APP_DIR / "credentials" / "token.json"
"""
def ensure_google_token():
    # Case 1: no token.json
    if not os.path.exists(TOKEN_PATH):
        run_connect_script()
        return

    # Case 2: load credentials
    try:
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    except Exception:
        run_connect_script()
        return

    # Case 3: valid but need verifying
    if creds and creds.valid:
        if verify_credentials(creds):
            return
        else:
            run_connect_script()
            return

    # Case 4: expired but refreshable
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            with open(TOKEN_PATH, "w", encoding="utf-8") as f:
                f.write(creds.to_json())

            # Validate after refreshing
            if verify_credentials(creds):
                return
            else:
                run_connect_script()
                return

        except Exception:
            run_connect_script()
            return

    # Case 5: expired and no refresh token
    run_connect_script()

def verify_credentials(creds):
    """
    Makes a minimal Google Calendar API request to confirm credentials really work.
    Returns True if request succeeds, False if authentication fails.
    """
    try:
        service = build("calendar", "v3", credentials=creds)
        service.events().list(calendarId=CAL_ID, maxResults=1).execute()
        return True
    except Exception:
        return False

def run_connect_script():
    subprocess.run(
        [sys.executable, "-m", "app.tasks.connect"],
        check=True,
        #cwd=CURR_DIR
    )

app = create_app()

if __name__ == '__main__':
    ensure_google_token()
    app.run(debug=True)