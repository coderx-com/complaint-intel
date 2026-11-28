"""One-time backfill: archived CFPB complaint narratives (FOIA Reading Room) -> GCS -> bronze.raw_narratives.

CFPB stopped publishing narratives on 2026-08-14; the archive is static, so this runs once, not daily.
Only rows that actually contain a narrative are kept.
"""
import csv, gzip, io, os, sys, tempfile, time, urllib.request, zipfile
from google.cloud import bigquery, storage
try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

csv.field_size_limit(10**9)
PROJECT = os.getenv("PROJECT", "complaint-intel")
BUCKET = os.environ["BUCKET"]
BASE = "https://files.consumerfinance.gov/f/documents/"
FILES = os.getenv("NARRATIVE_FILES", ",".join([
    "CCDB_Export_8_November_2024_through_December_2024.zip",
    "CCDB_Export_9_January_2025_through_February_2025.zip",
    "CCDB_Export_10_March_2025_through_April_2025.zip",
    "CCDB_Export_11_May_2025_through_June_2025.zip",
    "CCDB_Export_12_July_2025_through_August_2025.zip",
    "CCDB_Export_13_September_2025_through_October_2025.zip",
    "CCDB_Export_14_November_2025_through_December_2025.zip",
])).split(",")
BLOB = "narratives/narratives_archive.csv.gz"
NEED = ["Complaint ID", "Date received", "Product", "Issue", "Company", "Consumer complaint narrative"]
COLS = ["complaint_id", "date_received", "product", "issue", "company", "narrative", "source_file"]


def main():
    t0, tmp = time.time(), tempfile.mkdtemp()
    out = os.path.join(tmp, "narratives.csv.gz")
    total_rows = total_kept = 0
    with gzip.open(out, "wt", newline="", encoding="utf-8") as g:
        w = csv.writer(g)
        w.writerow(COLS)
        for f in FILES:
            zpath = os.path.join(tmp, f)
            print(f"downloading {f}", flush=True)
            urllib.request.urlretrieve(BASE + f, zpath)
            rows = kept = 0
            with zipfile.ZipFile(zpath) as z, z.open(z.namelist()[0]) as fh:
                r = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", newline=""))
                missing = [c for c in NEED if c not in (r.fieldnames or [])]
                if missing:
                    sys.exit(f"SCHEMA DRIFT in {f}: missing {missing}")
                for row in r:
                    rows += 1
                    text = (row["Consumer complaint narrative"] or "").strip()
                    if text:
                        w.writerow([row["Complaint ID"], row["Date received"], row["Product"], row["Issue"],
                                    row["Company"], text, f])
                        kept += 1
            os.remove(zpath)
            share = kept / rows if rows else 0
            print(f"  {f}: rows={rows:,} narratives={kept:,} ({share:.1%})", flush=True)
            total_rows += rows
            total_kept += kept

    print(f"uploading gs://{BUCKET}/{BLOB}", flush=True)
    storage.Client(project=PROJECT).bucket(BUCKET).blob(BLOB).upload_from_filename(out, timeout=900)
    os.remove(out)

    bq = bigquery.Client(project=PROJECT)
    table = f"{PROJECT}.bronze.raw_narratives"
    bq.load_table_from_uri(
        f"gs://{BUCKET}/{BLOB}", table,
        job_config=bigquery.LoadJobConfig(
            source_format="CSV", skip_leading_rows=1, allow_quoted_newlines=True,
            write_disposition="WRITE_TRUNCATE",
            schema=[bigquery.SchemaField(c, "STRING") for c in COLS])).result()
    t = bq.get_table(table)
    status = "ok" if t.num_rows == total_kept else "row_mismatch"
    print(f"{status}: archive rows={total_rows:,} narratives kept={total_kept:,} loaded={t.num_rows:,} "
          f"size={t.num_bytes / 2**30:.2f} GiB in {time.time() - t0:.0f}s")
    if status != "ok":
        sys.exit(1)


if __name__ == "__main__":
    main()
