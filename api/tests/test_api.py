"""API tests with BigQuery stubbed out: they check validation, routing and response shape, not SQL results."""
import pytest
from fastapi.testclient import TestClient

import api.main as m


@pytest.fixture
def client(monkeypatch):
    calls = []

    def fake_run_query(sql, params=(), cache=True):
        calls.append((sql, {p.name: p.value for p in params}))
        if "load_manifest" in sql:
            return [{"status": "ok", "snapshot_date": "2026-11-28", "rows_loaded": 10}]
        if "@company" in sql and dict((p.name, p.value) for p in params).get("company") == "NOPE":
            return []
        if "agg_company_root_cause" in sql:
            return [{"root_cause": "fees_charges", "complaints": 30, "avg_severity": 2.5,
                     "pct_flagged": 0.1, "company_labeled": 42}]
        return [{"ok": True}]

    monkeypatch.setattr(m, "run_query", fake_run_query)
    c = TestClient(m.app)
    c.calls = calls
    return c


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["last_load"]["status"] == "ok"


def test_limit_is_capped(client):
    assert client.get("/api/complaints?limit=101").status_code == 422


def test_date_range_is_capped(client):
    r = client.get("/api/complaints?date_from=2024-01-01&date_to=2026-01-01")
    assert r.status_code == 400


def test_reversed_dates_rejected(client):
    assert client.get("/api/complaints?date_from=2026-02-01&date_to=2026-01-01").status_code == 400


def test_unknown_company_404(client):
    assert client.get("/api/companies/NOPE/weekly").status_code == 404


def test_detail_requires_date(client):
    assert client.get("/api/complaints/123").status_code == 422


def test_params_are_bound_not_interpolated(client):
    evil = "x' OR 1=1 --"
    client.get("/api/companies", params={"q": evil})
    sql, params = client.calls[-1]
    assert evil not in sql and params["q"] == evil


def test_state_uppercased(client):
    client.get("/api/complaints?state=ny")
    assert client.calls[-1][1]["state"] == "NY"


def test_company_root_causes_shape(client):
    r = client.get("/api/companies/ACME/root-causes")
    assert r.status_code == 200
    body = r.json()
    assert body["labeled"] == 42 and "company_labeled" not in body["rows"][0]


def test_company_root_causes_empty_is_not_404(client):
    r = client.get("/api/companies/NOPE/root-causes")
    assert r.status_code == 200 and r.json() == {"labeled": 0, "rows": []}


def test_root_cause_filter_is_validated(client):
    assert client.get("/api/complaints?root_cause=made_up").status_code == 422
    assert client.get("/api/complaints?root_cause=fees_charges").status_code == 200
    assert client.calls[-1][1]["root_cause"] == "fees_charges"
