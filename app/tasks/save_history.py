import json 
import os
from app.config import HISTORY_PATH, DATA_CLEAN_3_PATH, LOG_PATH, configure_logging

configure_logging()

import logging

def save_history(history_file, current_file):
    """
    Append job offers from the current run to the historical database.

    Args:
        history_file (str): Path to the JSON file storing historical entries.
        current_file (str): Path to the JSON file generated during the previous run,
            containing new job offers that should now be added to history.

    Returns:
        None

    Raises:
        ValueError: If either file does not contain a list of entries.
        OSError: If reading or writing the JSON files fails.
    """
    try:
        with open(history_file, "r") as file:
            history_data = json.load(file) 
    except (FileNotFoundError, json.JSONDecodeError):
        history_data = []
    
    try:
        with open(current_file, "r") as current:
            current_data = json.load(current)
    except (FileNotFoundError, json.JSONDecodeError):
        current_data = []
    
    if not isinstance(history_data, list) or not isinstance(current_data, list): 
        raise ValueError("Invalid data format. Expected a list.")
    
    if current_data:
        history_data.extend(current_data)

        with open(history_file, "w") as file:
            json.dump(history_data, file, indent=4, ensure_ascii=False) 

        logging.info("Previous job offers successfully saved in history.")
    
    else:
        logging.info("No job offers to save to history.")

if __name__ == "__main__":
    logging.info(f"Starting {os.path.basename(__file__)}")
    save_history(HISTORY_PATH, DATA_CLEAN_3_PATH)