# Job Filter & Tracker

This application automates the extraction, cleaning, and organization of job offers from your inbox. After registering for several job-alert services, the volume and redundancy of emails quickly becomes unmanageable. This tool reduces that noise by identifying new job offers, removing duplicates, and presenting only unique, relevant results in a simple web interface.

The app retrieves job-related emails, extracts titles and links, removes repeated and previously seen offers, and displays the new ones in your browser. You can save offers of interest, mark applications as submitted, and track your status through a small local database.  
Additional pages allow you to manage calendar events and store useful links.

## Intended Use

This project is designed for **personal use on a local machine**.  
It processes emails from a single Gmail account and stores data locally.  
It is not intended as a multi-user or production-grade service.

## Data & Privacy

- All data is processed locally.
- No job data is sent to third parties except the configured LLM provider.
- Gmail access is limited to the permissions requested during OAuth authorization.
- The database and logs remain on your machine.

## Features

### Job Offer Processing

- Connects to your Gmail inbox.
- Reads and processes job-related emails.
- Extracts job titles and URLs.
- Removes duplicates and old offers.
- Displays only newly detected unique offers.
- Lets you save offers and track application status.

### Calendar & Links

- View and add calendar events.
- Store personal links.

## Architecture Overview

### Core Tasks

- `connect.py` — Connects to Gmail.
- `save_history.py` — Moves processed offers to history.
- `archive_and_delete_history.py` — Archives or deletes history older than 21 days.
- `fetch.py` — Fetches job emails, extracts titles/links, moves messages to trash.
- `llm_cleaning.py` — Uses an LLM to clean and categorize text.
- `clean_after_llm.py` — First deduplication pass.
- `second_clean_after_llm.py` — Removes previously seen offers.

### Additional Tools

- Manual history archiving and deletion.
- Debug utilities:
  - debug mode for manual inspection
  - `test_fetching.py`
  - `testing_llm.ipynb`
  - `testing_cleaning_after_llm.py`
  - CSV files listing cross-duplicates

## LLM Configuration

- `llm_cleaning.py` handles text cleaning and categorization using a large language model.
- The default configuration expects an **OpenAI-compatible API**.
- To use a different provider or a local model, adjust:
  - the client initialization,
  - the model name,
  - and the request/response handling logic in `llm_cleaning.py`.

If no LLM is configured, this step must be disabled or replaced, as downstream
cleaning steps expect normalized output.

## Test Files

Testing is performed manually. The following files support validation of
the processing steps.

### Testing fetching offers from emails

**File:** `testing_fetching.ipynb`  
Verifies that extracted offers correspond to the content of the original emails.

### Testing LLM processing

**File:** `testing_llm.ipynb`  
Used to confirm that the LLM categorizes and cleans extracted job information correctly.

### Testing `clean_after_llm`

**File:** `testing_clean_after_llm.py`  
Run from the `tasks` folder:

```bash
python3 -m tests.testing_clean_after_llm
```

### Testing `second_clean_after_llm`

Each run generates a file listing offers removed because they were already present in the history.  
These files are stored in the `log` directory and should be periodically deleted.

## Setup Requirements

### Google Cloud

1. Create a Google Cloud project.
2. Create an OAuth 2.0 **Desktop** client and download the credentials JSON.
3. Enable the **Gmail API** and **Google Calendar API**.
4. Add your Gmail address as an OAuth test user.

### Environment Variables

Create a `.env` file:

```env
FLASK_SECRET_KEY=your-secret-key
LLM_API_KEY=your-llm-api-key
```

### Python Environment

The application is built with Flask and uses Flask-Migrate for database migrations.

```bash
pip install -r requirements.txt
```

### Database Initialization

This application uses a small local database to track saved offers, application
status, and tasks.

After cloning the repository, initialize the database schema **once**:

```bash
flask db upgrade
```

> **Note**  
> The repository already contains the initial migration.  
> Do **not** run `flask db init` after cloning.

## Running the Application

Typical workflow:
- **First run**: authorize Gmail access, initialize the database, run the full pipeline.
- **Regular use**: run the pipeline periodically to fetch and process new offers.

> **Note**  
> Application and logging settings (e.g. Flask debug mode, logging behavior)
> can be adjusted in `app/config.py`.

### Option 1: Run the full pipeline via a Bash script

Create a shell script (e.g. `run_app.sh`):

```bash
#!/bin/bash
set -e

source path/to/your/venv/bin/activate
cd /path/to/jobfilter

python -m app.tasks.connect
python -m app.tasks.save_history
python -m app.tasks.archive_and_delete_history
python -m app.tasks.fetch
python -m app.tasks.llm_cleaning
python -m app.tasks.clean_after_llm
python -m app.tasks.second_clean_after_llm

python run.py
```

### Option 2: Run individual modules

```bash
python -m app.tasks.fetch
python -m app.tasks.llm_cleaning
python -m app.tasks.clean_after_llm

python run.py
```

## License

This project is released under the MIT License.
