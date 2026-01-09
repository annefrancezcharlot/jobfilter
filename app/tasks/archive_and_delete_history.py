import os
from datetime import datetime, timezone, timedelta
import json
from app.config import HISTORY_PATH, configure_logging

configure_logging()

import logging

def load_json(file_path):
    """
    Load a JSON file from disk.

    Args:
        file_path (str): Path to the JSON file.

    Returns:
        list: Parsed JSON content, or an empty list if the file is missing or invalid.
    """
    try:
        with open(file_path, "r") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError):
        logging.info(f"No valid JSON file found at {file_path}.")
        return []
    
def archive_history(data):
    """
    Archive a list of history entries into a timestamped file.

    Args:
        data (list): History entries to store in the archive directory.

    Returns:
        None

    Raises:
        OSError: If the file cannot be written.
    """
    archive_folder = "archive"
    os.makedirs(archive_folder, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archived_file = os.path.join(archive_folder, f"history_{timestamp}.json")
    with open(archived_file, "w") as f:
        json.dump(data, f, indent=2)
    logging.info(f"Archived {len(data)} entries to {archived_file}")

def to_date(entry):
    """
    Parse the 'date' field of a history entry into a datetime object.

    Args:
        entry (dict): A historical job record containing a 'date' field.

    Returns:
        datetime | None: Parsed datetime object or None if parsing fails.
    """
    try:
        return datetime.fromisoformat(entry["date"])
    except Exception:
        return None

def archive_and_delete_history(file_path, *, days=21):
    """
    Archive and remove history entries older than a threshold.

    Args:
        file_path (str): Path to the main history JSON file.
        days (int): Number of days to keep in the main history file.

    Returns:
        None

    Raises:
        OSError: If reading or writing history files fails.
    """

    data = load_json(file_path)

    now = datetime.now(timezone.utc)
    cut_off = now - timedelta(days=days)


    old_data = []
    data_to_keep = []

    for d in data:
        dt = to_date(d)

        if not dt:
            data_to_keep.append(d)
            continue

        if dt < cut_off:
            old_data.append(d)
        else:
            data_to_keep.append(d)

    if old_data:
        archive_history(old_data)
    
    with open(file_path, "w") as f:
        json.dump(data_to_keep, f, indent=2)

    logging.info(f"Kept {len(data_to_keep)} entries. Archived {len(old_data)}.")

if __name__=="__main__":
    logging.info(f"Starting {os.path.basename(__file__)}")
    archive_and_delete_history(HISTORY_PATH)