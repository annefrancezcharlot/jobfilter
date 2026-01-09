import pandas as pd
import tasks.clean_after_llm as cl
from config import DATA_CLEAN_1_PATH

df = pd.read_json(DATA_CLEAN_1_PATH)

deduped, duplicates, clusters, rows= cl.clean_and_filter_data(df)


steps = [
        "removed after deduplication",
        "rows removed with unknown in the title",
        "rows removed with pharma in the title",
        "rows removed after fuzzy dedupe"
            ]
    
print(f"Starting with {rows[0]} rows")
print(f"{rows[0] - rows[-1]} were removed in total.")
print(f"{rows[0] - rows[1]} {steps[0]}")
print(f"{rows[1] - rows[2]} {steps[1]}")
print(f"{rows[2] - rows[3]} {steps[2]}")
print(f"{rows[3] - rows[4]} {steps[3]}")
print(f"{deduped.shape[0]} rows left")

duplicates = duplicates[["title", "company", "location"]].sort_values(by="title")
duplicates.to_csv("duplicates.csv", index=False)

cl.see_fuzzy_dedupe(clusters)