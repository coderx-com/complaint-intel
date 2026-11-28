# Pipeline image: daily ingest -> dbt build -> release bronze storage. Runs as a Cloud Run job.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    DBT_RUN_CACHE_DISABLED=true \
    DBT_PROFILES_DIR=/app/dbt/profiles
COPY ingest/requirements.txt ingest/requirements.txt
COPY dbt/requirements.txt dbt/requirements.txt
RUN pip install --no-cache-dir -r ingest/requirements.txt -r dbt/requirements.txt
COPY ingest/ ingest/
COPY dbt/ dbt/
COPY pipeline/run.sh pipeline/run.sh
RUN chmod +x pipeline/run.sh
CMD ["pipeline/run.sh"]
