# Complaint Intelligence Platform

![CI](https://github.com/coderx-com/complaint-intel/actions/workflows/ci.yml/badge.svg)

A serverless data platform on Google Cloud that ingests the CFPB consumer complaint database every day,
models it in BigQuery with dbt, and serves a risk dashboard for financial institutions.

**Live demo:** https://complaint-intel-ubtcqmatia-uc.a.run.app

| | |
| --- | --- |
| Data | 19.5M CFPB complaints scanned daily; 12.6M (last 24 months) kept; 1.38M archived narratives |
| Pipeline | Cloud Run job, daily at 06:23 ET: ingest → freshness check → `dbt build` (30 tests) → release staging storage |
| Serving | FastAPI + React on Cloud Run (scales to zero) |
| Cost | $0/month on the GCP free tier, behind a $5 budget alert and spend cap |

## Why

Banks' complaint-management and compliance teams need to spot surging problems (account closures, fees,
credit-report errors) before regulators do. This platform answers: which institutions and products are
seeing complaint spikes, how well companies respond, and what consumers actually wrote.

## Architecture

```mermaid
flowchart LR
    S[Cloud Scheduler<br/>daily 06:23 ET] --> J
    subgraph J[Cloud Run job: pipeline]
      I[ingest/main.py<br/>schema check, 24-month filter] --> D[dbt build<br/>silver + gold + tests] --> R[truncate bronze]
    end
    C[(CFPB snapshot<br/>373 MB zip / 5.9 GB CSV)] --> I
    I --> G[(Cloud Storage<br/>latest snapshot.csv.gz)]
    G --> B[(BigQuery bronze)]
    B --> D
    A[(CFPB narratives archive<br/>FOIA Reading Room)] -->|one-time backfill| B
    D --> SV[(silver)] --> GD[(gold)]
    GD --> API[FastAPI<br/>Cloud Run service] --> UI[React dashboard]
```

| Layer | Tables | Notes |
| --- | --- | --- |
| Bronze | `raw_complaints`, `raw_narratives`, `load_manifest` | All-STRING landing tables. `raw_complaints` is emptied after each successful run; the gzipped snapshot in Cloud Storage is the replay copy. |
| Silver | `stg_complaints`, `stg_narratives`, `classify_sample`, `eval_set` | Typed, deduplicated. `stg_complaints` is incremental: MERGE on `complaint_id`, writing only rows whose content hash changed. |
| Gold | `agg_company_weekly`, `issue_surges`, `fct_complaints` | Weekly company metrics, surge detection, and an API-facing facts view. |

## Engineering decisions

**Change data capture from a full snapshot.** CFPB publishes one full CSV, not a change feed. Each run hashes
the business columns of every complaint and MERGEs only new or changed rows into silver, keeping
`first_seen_date` and `last_changed_date` per complaint. Verified: reloading an identical 12.6M-row snapshot
merges 0 rows.

**Data contracts that stop the pipeline.**
- The ingest job compares the CSV header to the expected 15 columns and exits on any drift instead of loading bad data.
- Every run writes a manifest row (fetched / kept / malformed / loaded). A dbt test fails if loaded rows ≠ rows in bronze.
- 30 dbt tests: uniqueness and not-null keys, accepted values, freshness (warn at 36 h, error at 72 h),
  and range checks on percentages.

**Handling a source deprecation.** On Aug 14, 2026 the CFPB stopped publishing complaint narratives and
retired its JSON export. The pipeline was rebuilt around two sources: the daily structured CSV for metrics,
and the FOIA Reading Room narratives archive (Dec 2011 – Aug 14, 2026) as a one-time backfill joined on
`complaint_id`.

**Publication lag is modeled, not ignored.** CFPB publishes a complaint only after the company responds.
Daily counts measured on 2026-11-28:

| Days since received | Count vs. settled weekday level (~32–34K) |
| --- | --- |
| 1–2 days | −85% to −95% |
| 8–12 days | −15% to −20% |
| 15+ days | complete |

Gold tables carry an `is_mature` flag (weeks ending more than 15 days before the latest data). Surge detection
only fires on mature weeks, and the dashboard draws immature weeks dashed. Without this, every week would
show a false ~50% drop.

**Surge detection.** For each product × issue, weekly volume is compared to the previous 8 weeks:
z = (this week − mean) / stddev. A surge needs z > 3, at least 25 complaints, and 6 weeks of history.
Example found: *Checking or savings account → Managing an account*, week of 2026-10-19: 1,333 complaints,
z = 5.4.

**Cost controls.**
- BigQuery: every dbt query is capped at 20 GiB scanned and every API query at 2 GiB. Tables are partitioned
  by month and clustered by product and company.
- The single-complaint endpoint requires the complaint's date so BigQuery prunes to one monthly partition
  instead of scanning ~4 GiB.
- Storage: 9.68 GiB before releasing bronze after each run, about 5.8 GiB after (free tier: 10 GiB).
- Cloud Run: scales to zero, max 2 instances. Artifact Registry keeps only the 2 newest images.

**Least-privilege service accounts.** `app-runtime` can only read BigQuery; `pipeline-runner` can write
BigQuery and the bucket; `pipeline-scheduler` can only start the job. No keys exist; workloads use their
attached service accounts.

## Data findings

- **65% of all complaints since 2011 arrived in the last 24 months** (12.6M of 19.5M).
- **Narrative coverage collapsed in 2026**: 32.7% of Jan–Feb 2025 complaints have a narrative, vs 3.3% in
  Jan–Feb 2026 and 2.7% in June 2026.
- **26 complaints** in the narratives archive are missing from the current live snapshot.
- Credit reporting is 73% of narrative complaints, so the evaluation set is balanced (20 per product) rather
  than proportional.

## AI classification

Gemini 3.5 Flash-Lite labels each archived narrative with a root cause (8 classes), a severity (1–5) and a
regulatory flag. Requests carry 10 complaints and return schema-constrained JSON; every label is validated
(enum, range, complaint id) and invalid ones are retried. The job is paced to the API quota and resumes where it
stopped. Classifying the 220-complaint eval set took 22 requests on the free tier.

**Evaluation design.** 220 complaints, balanced at 20 per product (credit reporting is 73% of the population,
so a proportional sample would mostly measure one easy class), split dev 52 / test 168. The prompt was revised
once on dev (v1 → v2: tighter rules for the regulatory flag, `customer_service` and `other`) and the test split
was scored once. Rules: [`eval/LABELING_GUIDE.md`](eval/LABELING_GUIDE.md).

**Reference labels are LLM-generated, not human.** They were written by an independent model (Claude) from the
same guide, without seeing Gemini's output, and are marked in the `labeler` column of `eval/labels.csv`. These
numbers therefore measure agreement between two models and likely overstate accuracy against human judgment.

| Metric | v1, dev (n=52) | v2, dev (n=52) | **v2, held-out test (n=168)** |
| --- | --- | --- | --- |
| Root-cause agreement | 71.2% | 73.1% | **78.6%** |
| Root-cause macro-F1 | 0.637 | 0.736 | **0.719** |
| Agreement re-weighted by real product mix | — | — | **84.5%** |
| Severity MAE / within ±1 | 0.40 / 98.1% | 0.46 / 94.2% | **0.36 / 98.2%** |
| Regulatory flag precision / recall / F1 | 0.20 / 0.88 / 0.33 | 0.43 / 0.38 / 0.40 | **0.66 / 0.81 / 0.72** |

Re-weighted agreement is omitted for dev: credit reporting carries 73% of the weight but has one dev row.

**Known weaknesses (test set).** Prepaid card complaints agree only 40% of the time: gift cards that cannot be
used are read as fee disputes (`account_access_servicing → fees_charges`, the most common confusion, 8 cases).
`other` has recall 0.38. `customer_service` has only 2 test examples, too few to evaluate.

**In the product.** Labels land in `silver.ai_labels` (append-only, tagged with prompt version and model). dbt
selects the production prompt via a single variable and builds `gold.complaint_labels` and
`gold.agg_company_root_cause`. The dashboard shows each company's root-cause mix, mean severity and
regulatory-flag rate (hidden below 20 labeled complaints), and the explorer filters and displays labels per
complaint. Labels cover a stratified sample of archived narratives from complaints received Nov 2024 – Dec 2025.

## Run it yourself

Prerequisites: a GCP project with billing, `gcloud`, Python 3.12, Node 22.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r ingest/requirements.txt -r dbt/requirements.txt -r api/requirements.txt
echo "BUCKET=<your-bucket>" > .env
export DBT_RUN_CACHE_DISABLED=true          # see note below

python ingest/main.py                       # daily snapshot -> bronze
python ingest/narratives_backfill.py        # one-time narratives archive -> bronze
cd dbt && dbt build && cd ..                # silver + gold + tests
bash infra/deploy.sh                        # Cloud Run app, pipeline job, schedule
```

Note: dbt 1.12 bundles a cloud state-cache plugin (`dbt-state`) that prompts for a dbt account login.
`DBT_RUN_CACHE_DISABLED=true` turns it off so the pipeline stays self-contained.

## Repository

```
ingest/    daily snapshot ingest + one-time narratives backfill
dbt/       silver and gold models, tests, prod profile
api/       FastAPI service + tests
web/       React + Vite + TypeScript dashboard
pipeline/  Cloud Run job image and runner
infra/     deploy script, Cloud Build config, image cleanup policy
eval/      labeling guide and export script
```

## Limitations

- Complaint counts are unverified allegations and scale with company size; the dashboard shows them as
  signals, not findings.
- Two manually triggered runs can overlap. The MERGE is idempotent and the row-count test catches an emptied
  bronze table, but there is no lock; the daily schedule runs once.
- Narratives exist only for complaints received before Aug 14, 2026.

Data: [CFPB Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/)
and [narratives archive](https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/).
