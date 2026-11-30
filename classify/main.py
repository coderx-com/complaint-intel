"""Classify complaint narratives with Gemini: root cause, severity, regulatory flag.

Resumable and quota-aware:
- skips complaints already labeled for this PROMPT_VERSION + MODEL (re-run any time to continue)
- sends BATCH_SIZE complaints per request and paces requests to RPM
- stops cleanly after RPD requests, or when the API reports the daily quota is exhausted
- appends each batch to silver.ai_labels immediately, so a crash loses at most one batch

Usage:
  python classify/main.py --scope eval     # the 220 eval complaints first (fast prompt iteration)
  python classify/main.py --scope sample   # the full ~20.6K classification sample
"""
import argparse, datetime as dt, json, os, sys, time
from typing import Literal

from google import genai
from google.cloud import bigquery
from pydantic import BaseModel, Field
try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

PROJECT = os.getenv("PROJECT", "complaint-intel")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")      # pinned, never a -latest alias
PROMPT_VERSION = os.getenv("PROMPT_VERSION", "v1")
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "10"))
RPM = int(os.getenv("GEMINI_RPM", "10"))
RPD = int(os.getenv("GEMINI_RPD", "500"))
LABELS_TABLE = f"{PROJECT}.silver.ai_labels"
PROMPT_PATH = os.path.join(os.path.dirname(__file__), "prompts", f"{PROMPT_VERSION}.txt")

RootCause = Literal["credit_report_error", "fraud_unauthorized", "fees_charges", "debt_collection_conduct",
                    "account_access_servicing", "lending_decision", "customer_service", "other"]


class Label(BaseModel):
    complaint_id: int
    root_cause: RootCause
    severity: int = Field(ge=1, le=5)
    regulatory_flag: bool
    confidence: float = Field(ge=0, le=1)


SCHEMA = [bigquery.SchemaField(n, t) for n, t in [
    ("complaint_id", "INT64"), ("root_cause", "STRING"), ("severity", "INT64"), ("regulatory_flag", "BOOL"),
    ("confidence", "FLOAT64"), ("model", "STRING"), ("prompt_version", "STRING"), ("labeled_at", "TIMESTAMP")]]


def ensure_table(bq: bigquery.Client):
    try:
        bq.get_table(LABELS_TABLE)
    except Exception:
        bq.create_table(bigquery.Table(LABELS_TABLE, schema=SCHEMA))
        print(f"created {LABELS_TABLE}")


def pending(bq: bigquery.Client, scope: str, limit: int | None) -> list[dict]:
    src = "silver.eval_set" if scope == "eval" else "silver.classify_sample"
    sql = f"""
        SELECT s.complaint_id, s.product, s.issue, s.narrative
        FROM `{PROJECT}.{src}` s
        LEFT JOIN (SELECT DISTINCT complaint_id FROM `{LABELS_TABLE}`
                   WHERE prompt_version = @pv AND model = @model) l USING (complaint_id)
        WHERE l.complaint_id IS NULL
        ORDER BY s.complaint_id
        {"LIMIT @lim" if limit else ""}"""
    params = [bigquery.ScalarQueryParameter("pv", "STRING", PROMPT_VERSION),
              bigquery.ScalarQueryParameter("model", "STRING", MODEL)]
    if limit:
        params.append(bigquery.ScalarQueryParameter("lim", "INT64", limit))
    return [dict(r) for r in bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result()]


def build_prompt(template: str, batch: list[dict]) -> str:
    items = [{"complaint_id": r["complaint_id"], "product": r["product"], "issue": r["issue"],
              "narrative": r["narrative"][:6000]} for r in batch]
    return template + "\n" + json.dumps(items, ensure_ascii=False)


def validate(raw: list, batch_ids: set[int]) -> tuple[list[Label], int]:
    """Keep well-formed labels for ids in this batch (first one wins); count everything else as rejected."""
    good, seen = [], set()
    for item in raw:
        try:
            lab = Label.model_validate(item)
        except Exception:
            continue
        if lab.complaint_id in batch_ids and lab.complaint_id not in seen:
            good.append(lab)
            seen.add(lab.complaint_id)
    return good, len(batch_ids) - len(good)


def is_daily_quota(err: Exception) -> bool:
    s = str(err).lower()
    return "429" in s and ("per day" in s or "perday" in s or "daily" in s)


def is_retryable(err: Exception) -> bool:
    s = str(err).lower()
    return any(k in s for k in ("429", "resource_exhausted", "500", "503", "unavailable", "deadline", "timeout", "timed out"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=["eval", "sample"], default="eval")
    ap.add_argument("--limit", type=int, default=None, help="max complaints this run")
    args = ap.parse_args()

    bq = bigquery.Client(project=PROJECT)
    ensure_table(bq)
    todo = pending(bq, args.scope, args.limit)
    max_requests = min(RPD, -(-len(todo) // BATCH_SIZE)) if todo else 0
    print(f"model={MODEL} prompt={PROMPT_VERSION} scope={args.scope} pending={len(todo):,} "
          f"batch={BATCH_SIZE} rpm={RPM} rpd={RPD} -> up to {max_requests} requests this run")
    if not todo:
        return

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={"timeout": 120_000})
    template = open(PROMPT_PATH, encoding="utf-8").read()
    gap = 60.0 / RPM
    requests = labeled = rejected = 0
    t0 = time.time()

    for i in range(0, len(todo), BATCH_SIZE):
        if requests >= RPD:
            print(f"reached RPD={RPD}; re-run later to continue")
            break
        batch = todo[i:i + BATCH_SIZE]
        ids = {r["complaint_id"] for r in batch}
        for attempt in range(5):
            started = time.time()
            try:
                requests += 1
                resp = client.models.generate_content(
                    model=MODEL, contents=build_prompt(template, batch),
                    config={"response_mime_type": "application/json", "response_schema": list[Label],
                            "temperature": 0})
                raw = json.loads(resp.text)
                break
            except Exception as e:  # noqa: BLE001 - API errors arrive as several exception types
                if is_daily_quota(e):
                    print(f"daily quota exhausted after {requests} requests; re-run tomorrow to continue")
                    raw = None
                    break
                if not is_retryable(e) or attempt == 4:
                    raise
                wait = min(120, gap * 2 ** attempt)
                print(f"  retryable error ({str(e)[:80]}...); waiting {wait:.0f}s")
                time.sleep(wait)
        else:
            raw = None
        if raw is None:
            break

        good, bad = validate(raw if isinstance(raw, list) else [], ids)
        if good:
            now = dt.datetime.now(dt.timezone.utc).isoformat()
            rows = [{**g.model_dump(), "model": MODEL, "prompt_version": PROMPT_VERSION, "labeled_at": now}
                    for g in good]
            bq.load_table_from_json(rows, LABELS_TABLE, job_config=bigquery.LoadJobConfig(
                schema=SCHEMA, write_disposition="WRITE_APPEND")).result()
        labeled += len(good)
        rejected += bad
        done = i + len(batch)
        if requests % 10 == 0 or done >= len(todo):
            print(f"  {done:,}/{len(todo):,} processed, {labeled:,} labeled, {rejected} rejected, "
                  f"{requests} requests, {time.time() - t0:.0f}s")
        time.sleep(max(0.0, gap - (time.time() - started)))

    print(f"done: labeled={labeled:,} rejected={rejected} requests={requests} in {time.time() - t0:.0f}s")
    if rejected:
        print("rejected complaints stay pending and are retried on the next run")


if __name__ == "__main__":
    sys.exit(main())
