#!/bin/sh
# Daily pipeline. Any failing step stops the run (set -e), so bronze is only released after dbt succeeds.
set -eu
start=$(date +%s)

echo "== 1/4 ingest: CFPB snapshot -> GCS -> bronze"
python ingest/main.py

cd dbt
echo "== 2/4 source freshness"
dbt source freshness --target prod

echo "== 3/4 dbt build (silver + gold + tests)"
# classify_sample and eval_set are frozen once built: rebuilding them daily would change the labeled eval set.
dbt build --target prod --exclude classify_sample eval_set
cd ..

echo "== 4/4 release bronze storage (the gzipped snapshot stays in GCS as the replay copy)"
python - <<'PY'
import os
from google.cloud import bigquery
c = bigquery.Client(project=os.getenv("PROJECT", "complaint-intel"))
c.query(f"TRUNCATE TABLE `{c.project}.bronze.raw_complaints`").result()
print("bronze.raw_complaints truncated")
PY

echo "== done in $(( $(date +%s) - start ))s"
