"""Complaint Intelligence API: read-only FastAPI service over the BigQuery gold layer.

Cost guards: every query is parameterized, capped by maximum_bytes_billed, and cached in memory.
Large-table lookups require a partition key (date) so BigQuery prunes to one month instead of scanning all.
"""
import datetime as dt
import os
import time
from typing import Optional

from fastapi import FastAPI, HTTPException, Path, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google.cloud import bigquery

PROJECT = os.getenv("PROJECT", "complaint-intel")
MAX_BYTES = int(os.getenv("MAX_BYTES_BILLED", str(2 * 1024**3)))   # 2 GiB per query
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "300"))
SIZE_TABLES = ["bronze.raw_complaints", "bronze.raw_narratives", "silver.stg_complaints",
               "silver.classify_sample", "gold.agg_company_weekly", "gold.issue_surges"]

app = FastAPI(title="Complaint Intelligence API", version="0.1.0")
_client: Optional[bigquery.Client] = None
_cache: dict = {}


def client() -> bigquery.Client:
    global _client
    if _client is None:
        _client = bigquery.Client(project=PROJECT)
    return _client


def T(name: str) -> str:
    return f"`{PROJECT}.{name}`"


def P(name: str, type_: str, value):
    return bigquery.ScalarQueryParameter(name, type_, value)


def _jsonable(v):
    return v.isoformat() if isinstance(v, (dt.date, dt.datetime)) else v


def run_query(sql: str, params=(), cache: bool = True) -> list[dict]:
    key = (sql, tuple((p.name, str(p.value)) for p in params))
    now = time.time()
    if cache and key in _cache and now - _cache[key][0] < CACHE_TTL:
        return _cache[key][1]
    cfg = bigquery.QueryJobConfig(query_parameters=list(params), maximum_bytes_billed=MAX_BYTES)
    rows = [{k: _jsonable(v) for k, v in dict(r).items()} for r in client().query(sql, job_config=cfg).result()]
    if cache:
        _cache[key] = (now, rows)
    return rows


# ---------------------------------------------------------------- endpoints

@app.get("/api/health")
def health():
    last = run_query(f"""
        SELECT status, snapshot_date, rows_loaded, duration_s, loaded_at
        FROM {T('bronze.load_manifest')} ORDER BY loaded_at DESC LIMIT 1""", cache=False)
    return {"status": "ok", "last_load": last[0] if last else None}


@app.get("/api/companies")
def companies(q: Optional[str] = Query(None, max_length=100), limit: int = Query(25, ge=1, le=100)):
    """Companies ranked by complaints over the last 26 weeks; optional name search."""
    return run_query(f"""
        SELECT company, SUM(complaints) AS complaints
        FROM {T('gold.agg_company_weekly')}
        WHERE week_start >= DATE_SUB(CURRENT_DATE(), INTERVAL 182 DAY)
          AND (@q IS NULL OR LOWER(company) LIKE CONCAT('%', LOWER(@q), '%'))
        GROUP BY company ORDER BY complaints DESC LIMIT @limit""",
        [P("q", "STRING", q), P("limit", "INT64", limit)])


@app.get("/api/companies/{company}/weekly")
def company_weekly(company: str = Path(max_length=200), product: Optional[str] = Query(None, max_length=200),
                   weeks: int = Query(52, ge=4, le=104)):
    """Weekly volume, % untimely and % relief for one company (all products, or one)."""
    rows = run_query(f"""
        SELECT week_start,
               SUM(complaints) AS complaints,
               SAFE_DIVIDE(SUM(untimely), SUM(complaints))    AS pct_untimely,
               SAFE_DIVIDE(SUM(with_relief), SUM(complaints)) AS pct_relief,
               LOGICAL_AND(is_mature)                         AS is_mature
        FROM {T('gold.agg_company_weekly')}
        WHERE company = @company AND (@product IS NULL OR product = @product)
          AND week_start >= DATE_SUB(CURRENT_DATE(), INTERVAL @days DAY)
        GROUP BY week_start ORDER BY week_start""",
        [P("company", "STRING", company), P("product", "STRING", product), P("days", "INT64", weeks * 7)])
    if not rows:
        raise HTTPException(404, "company not found or no complaints in range")
    return rows


@app.get("/api/companies/{company}/products")
def company_products(company: str = Path(max_length=200)):
    """Product mix for one company over the last 26 weeks."""
    rows = run_query(f"""
        SELECT product, SUM(complaints) AS complaints,
               SAFE_DIVIDE(SUM(untimely), SUM(complaints)) AS pct_untimely
        FROM {T('gold.agg_company_weekly')}
        WHERE company = @company AND week_start >= DATE_SUB(CURRENT_DATE(), INTERVAL 182 DAY)
        GROUP BY product ORDER BY complaints DESC""", [P("company", "STRING", company)])
    if not rows:
        raise HTTPException(404, "company not found or no complaints in range")
    return rows


@app.get("/api/surges")
def surges(weeks: int = Query(8, ge=1, le=52), limit: int = Query(50, ge=1, le=200)):
    """Flagged issue surges (z > 3 vs trailing 8 weeks, mature weeks only)."""
    return run_query(f"""
        SELECT week_start, product, issue, complaints,
               ROUND(baseline_mean, 1) AS baseline_mean, ROUND(z_score, 2) AS z_score
        FROM {T('gold.issue_surges')}
        WHERE is_surge AND week_start >= DATE_SUB(CURRENT_DATE(), INTERVAL @days DAY)
        ORDER BY week_start DESC, z_score DESC LIMIT @limit""",
        [P("days", "INT64", weeks * 7), P("limit", "INT64", limit)])


@app.get("/api/complaints")
def complaints(company: Optional[str] = Query(None, max_length=200),
               product: Optional[str] = Query(None, max_length=200),
               state: Optional[str] = Query(None, min_length=2, max_length=2),
               date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None,
               limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0, le=10_000)):
    """Paged complaint search. Date range defaults to the last 90 days, max 366, so queries stay pruned."""
    date_to = date_to or dt.date.today()
    date_from = date_from or date_to - dt.timedelta(days=90)
    if date_from > date_to:
        raise HTTPException(400, "date_from must be on or before date_to")
    if (date_to - date_from).days > 366:
        raise HTTPException(400, "date range is limited to 366 days")
    return run_query(f"""
        SELECT f.complaint_id, f.date_received, f.product, f.issue, f.company, f.state,
               f.company_response, f.is_timely, f.got_relief,
               s.complaint_id IS NOT NULL AS has_narrative
        FROM {T('gold.fct_complaints')} f
        LEFT JOIN {T('silver.classify_sample')} s USING (complaint_id)
        WHERE f.date_received BETWEEN @date_from AND @date_to
          AND (@company IS NULL OR f.company = @company)
          AND (@product IS NULL OR f.product = @product)
          AND (@state IS NULL OR f.state = @state)
        ORDER BY f.date_received DESC, f.complaint_id
        LIMIT @limit OFFSET @offset""",
        [P("date_from", "DATE", date_from), P("date_to", "DATE", date_to), P("company", "STRING", company),
         P("product", "STRING", product), P("state", "STRING", state.upper() if state else None),
         P("limit", "INT64", limit), P("offset", "INT64", offset)])


@app.get("/api/complaints/{complaint_id}")
def complaint_detail(complaint_id: int = Path(ge=1), date: dt.date = Query(...,
                     description="date_received of the complaint; lets BigQuery prune to one monthly partition")):
    """One complaint plus its archived narrative (if it is in the classification sample)."""
    rows = run_query(f"""
        SELECT f.*, s.narrative
        FROM {T('gold.fct_complaints')} f
        LEFT JOIN {T('silver.classify_sample')} s USING (complaint_id)
        WHERE f.complaint_id = @id AND f.date_received = @date""",
        [P("id", "INT64", complaint_id), P("date", "DATE", date)])
    if not rows:
        raise HTTPException(404, "complaint not found for that id and date")
    return rows[0]


@app.get("/api/metrics/pipeline")
def pipeline_metrics():
    """Recent ingest runs and table sizes, for the Pipeline health page."""
    runs = run_query(f"""
        SELECT snapshot_date, status, rows_fetched, rows_kept, rows_bad, rows_loaded, duration_s, loaded_at
        FROM {T('bronze.load_manifest')} ORDER BY loaded_at DESC LIMIT 14""", cache=False)
    tables = []
    for name in SIZE_TABLES:
        try:
            t = client().get_table(f"{PROJECT}.{name}")
            tables.append({"table": name, "rows": t.num_rows, "gib": round((t.num_bytes or 0) / 2**30, 3)})
        except Exception:  # table not built yet
            tables.append({"table": name, "rows": None, "gib": None})
    return {"runs": runs, "tables": tables,
            "total_gib": round(sum(t["gib"] or 0 for t in tables), 2)}


# ---------------------------------------------------------------- frontend (built React app)

DIST = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "web", "dist"))
if os.path.isdir(DIST):
    if os.path.isdir(os.path.join(DIST, "assets")):
        app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "not found")
        candidate = os.path.realpath(os.path.join(DIST, path))
        if path and candidate.startswith(DIST + os.sep) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(DIST, "index.html"))

if not os.path.isdir(DIST):
    from fastapi.responses import RedirectResponse

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/docs")
