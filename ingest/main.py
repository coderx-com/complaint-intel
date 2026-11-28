"""Daily CFPB snapshot -> GCS -> BigQuery bronze, with schema check and run manifest."""
import calendar, csv, datetime as dt, gzip, io, os, sys, tempfile, time, uuid, urllib.request, zipfile
from google.cloud import bigquery, storage
try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

SRC = os.getenv("SOURCE_URL", "https://files.consumerfinance.gov/ccdb/complaints.csv.zip")
PROJECT = os.getenv("PROJECT", "complaint-intel")
BUCKET = os.environ["BUCKET"]
MONTHS = int(os.getenv("MONTHS", "24"))
BLOB = "snapshots/latest/complaints.csv.gz"
EXPECTED = ["Date received", "Product", "Sub-product", "Issue", "Sub-issue", "Company public response",
            "Company", "State", "ZIP code", "Tags", "Submitted via", "Date sent to company",
            "Company response to consumer", "Timely response?", "Complaint ID"]
COLS = ["date_received", "product", "sub_product", "issue", "sub_issue", "company_public_response",
        "company", "state", "zip_code", "tags", "submitted_via", "date_sent_to_company",
        "company_response", "timely_response", "complaint_id"]
MANIFEST_SCHEMA = [bigquery.SchemaField(n, t) for n, t in [
    ("run_id", "STRING"), ("snapshot_date", "DATE"), ("cutoff_date", "DATE"), ("rows_fetched", "INT64"),
    ("rows_kept", "INT64"), ("rows_bad", "INT64"), ("rows_loaded", "INT64"), ("status", "STRING"),
    ("duration_s", "FLOAT64"), ("loaded_at", "TIMESTAMP")]]


def months_ago(d, months):
    """Same calendar day N months earlier (clamped to month end) - matches BigQuery DATE_SUB(.., INTERVAL N MONTH)."""
    y, m = divmod(d.year * 12 + d.month - 1 - months, 12)
    return dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def main():
    t0, run_id = time.time(), uuid.uuid4().hex[:12]
    today = dt.date.today()
    snap, cutoff = today.isoformat(), months_ago(today, MONTHS).isoformat()
    tmp = tempfile.mkdtemp()
    zpath, out = os.path.join(tmp, "src.zip"), os.path.join(tmp, "snapshot.csv.gz")

    print(f"[{run_id}] downloading {SRC}", flush=True)
    urllib.request.urlretrieve(SRC, zpath)

    fetched = kept = bad = 0
    with zipfile.ZipFile(zpath) as z, z.open(z.namelist()[0]) as fh, \
            gzip.open(out, "wt", newline="", encoding="utf-8") as g:
        reader = csv.reader(io.TextIOWrapper(fh, encoding="utf-8", newline=""))
        header = next(reader)
        if header != EXPECTED:
            sys.exit(f"SCHEMA DRIFT - expected {EXPECTED}, got {header}")
        writer = csv.writer(g)
        writer.writerow(COLS + ["snapshot_date"])
        for row in reader:
            fetched += 1
            if len(row) != len(EXPECTED):
                bad += 1
                continue
            if row[0] >= cutoff:
                writer.writerow(row + [snap])
                kept += 1
            if fetched % 1_000_000 == 0:
                print(f"  scanned {fetched:,} rows, kept {kept:,}", flush=True)
    os.remove(zpath)

    print(f"[{run_id}] uploading to gs://{BUCKET}/{BLOB}", flush=True)
    storage.Client(project=PROJECT).bucket(BUCKET).blob(BLOB).upload_from_filename(out, timeout=900)
    os.remove(out)

    bq = bigquery.Client(project=PROJECT)
    table = f"{PROJECT}.bronze.raw_complaints"
    bq.load_table_from_uri(
        f"gs://{BUCKET}/{BLOB}", table,
        job_config=bigquery.LoadJobConfig(
            source_format="CSV", skip_leading_rows=1, allow_quoted_newlines=True,
            write_disposition="WRITE_TRUNCATE",
            schema=[bigquery.SchemaField(c, "STRING") for c in COLS + ["snapshot_date"]])).result()
    loaded = bq.get_table(table).num_rows
    status = "ok" if loaded == kept else "row_mismatch"

    bq.load_table_from_json([{
        "run_id": run_id, "snapshot_date": snap, "cutoff_date": cutoff, "rows_fetched": fetched,
        "rows_kept": kept, "rows_bad": bad, "rows_loaded": loaded, "status": status,
        "duration_s": round(time.time() - t0, 1), "loaded_at": dt.datetime.now(dt.timezone.utc).isoformat()}],
        f"{PROJECT}.bronze.load_manifest",
        job_config=bigquery.LoadJobConfig(schema=MANIFEST_SCHEMA, write_disposition="WRITE_APPEND")).result()

    print(f"[{run_id}] {status}: fetched={fetched:,} kept={kept:,} bad={bad:,} loaded={loaded:,} "
          f"in {time.time() - t0:.0f}s")
    if status != "ok":
        sys.exit(1)


if __name__ == "__main__":
    main()
