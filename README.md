# Complaint Intelligence Platform
Serverless pipeline on GCP that ingests the CFPB consumer complaint snapshot daily, models it in BigQuery with dbt,
classifies archived complaint narratives with Gemini, and serves a risk dashboard (FastAPI + React on Cloud Run).
Status: in progress.
