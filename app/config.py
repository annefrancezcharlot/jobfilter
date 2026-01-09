import os
import logging
from logging.handlers import RotatingFileHandler


BASE_DIR = os.path.dirname(os.path.abspath(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'default_secret_key')
    SQLALCHEMY_DATABASE_URI = "sqlite:///job_applications.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    DEBUG = True
    
DOTENV_PATH = os.path.join(BASE_DIR, ".env")

SCOPES = [
    'https://www.googleapis.com/auth/gmail.modify',
    "https://www.googleapis.com/auth/calendar.events" 
]


CAL_ID = "primary"

# Log files
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_PATH = os.path.join(LOG_DIR, "jobfilter.log")

def configure_logging():
    handler = RotatingFileHandler(
        LOG_PATH,
        maxBytes=5_000_000,
        backupCount=5
    )

    logging.basicConfig(
        level=logging.DEBUG,
        handlers=[handler],
        format="%(asctime)s - %(levelname)s -%(message)s"
    )

DATA_DIR = os.path.join(BASE_DIR, "data_files")
os.makedirs(DATA_DIR, exist_ok=True)


CREDENTIALS_DIR = os.path.join(BASE_DIR, "credentials")
os.makedirs(CREDENTIALS_DIR, exist_ok=True)

TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
SCRIPTS_DIR = os.path.join(BASE_DIR, "tasks")

# Credential files
CREDENTIALS_PATH = os.path.join(CREDENTIALS_DIR, "credentials.json")
TOKEN_PATH = os.path.join(CREDENTIALS_DIR, "token.json")



# Data files
DATA_PATH = os.path.join(DATA_DIR, "job_listings.json")
HISTORY_ID_PATH = os.path.join(DATA_DIR, "last_history_id.json")
DATA_CLEAN_1_PATH = os.path.join(DATA_DIR, "job_listings_llm.json")
DATA_CLEAN_2_PATH = os.path.join(DATA_DIR, "cleaned_job_listings.json")
HISTORY_PATH = os.path.join(DATA_DIR, "history.json")
DATA_CLEAN_3_PATH = os.path.join(DATA_DIR, "cleaned_filtered_job_listings.json")

QUOTES_FILE = os.path.join(DATA_DIR, "quotes.json")

SAVED_JOBS_FILE = os.path.join(DATA_DIR, "saved_jobs.json")
SAVED_LINKS_FILE = os.path.join(DATA_DIR, "saved_links.json")
