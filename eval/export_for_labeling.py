"""Export silver.eval_set to eval/to_label.csv with empty label columns, for hand labeling in Google Sheets."""
import csv, os
from google.cloud import bigquery

PROJECT = os.getenv("PROJECT", "complaint-intel")
OUT = os.path.join(os.path.dirname(__file__), "to_label.csv")

rows = bigquery.Client(project=PROJECT).query(f"""
    SELECT complaint_id, split, product, issue, company, narrative
    FROM `{PROJECT}.silver.eval_set`
    ORDER BY split, product, complaint_id
""").result()

with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, quoting=csv.QUOTE_ALL)
    w.writerow(["complaint_id", "split", "product", "issue", "company", "narrative",
                "root_cause", "severity", "regulatory_flag", "notes"])
    n = 0
    for r in rows:
        w.writerow([r.complaint_id, r.split, r.product, r.issue, r.company, r.narrative, "", "", "", ""])
        n += 1
print(f"wrote {n} rows to {OUT}")
