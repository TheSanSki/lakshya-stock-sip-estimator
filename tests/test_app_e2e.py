"""Start the app on fixture data: every page returns 200 and every API returns a valid schema."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import PAGES, app
from lakshya.jobs import daily

FIX = Path(__file__).parent / "fixtures" / "daily"


@pytest.fixture
def fixture_store(tmp_path, monkeypatch, synthetic_planner_dir):
    home = tmp_path / "home"
    home.mkdir()
    shutil.copy(FIX / "config.toml", home / "config.toml")
    monkeypatch.setenv("LAKSHYA_HOME", str(home))
    monkeypatch.setenv("LAKSHYA_CONFIG_DIR", str(FIX / "config"))
    monkeypatch.setenv("LAKSHYA_RAW_DIR", str(FIX / "raw"))
    monkeypatch.setenv("LAKSHYA_MODE", "public")
    monkeypatch.setattr("lakshya.news.sentiment.available", lambda: False)
    assert daily.main(["--local", "--fixtures", str(FIX), "--today", "2026-12-10"]) == 0
    # Note: the job's --local flag switches the process to local mode, so the app below serves the local store.
    return home / "store"


def test_pages_and_apis(fixture_store):
    c = TestClient(app)
    for route in PAGES:
        r = c.get(route)
        assert r.status_code == 200, route
        assert (
            "Lakshya is an educational tool. It does not provide investment advice and is not registered with SEBI."
            in r.text
        )
        assert "yfinance" in r.text and "mfapi.in" in r.text  # source credits on every page
        assert r.headers["content-security-policy"].startswith("default-src 'self'")
    assert c.get("/static/vendor/chart.umd.min.js").status_code == 200

    assert c.get("/healthz").json() == {"ok": True}
    status = c.get("/api/status").json()
    assert {"prices", "news", "digest"} <= set(status["sources"])

    d = c.get("/api/digest").json()
    assert {"date", "alerts", "funds", "announcements", "news", "stale", "tested"} <= set(d)
    assert d["alerts"][0]["symbol"] == "SYNTHA"
    assert {"r", "AR", "z", "explanations"} <= set(d["alerts"][0])

    idx = c.get("/api/indices").json()
    assert [i["symbol"] for i in idx["indices"]] == ["^SYNIDX"]
    first = idx["indices"][0]
    assert {"date", "open", "high", "low", "close"} <= set(first["bars"][-1])
    summ = first["summary"]
    assert summ["date"] == "2026-12-10" and summ["low_52w"] <= summ["close"] <= summ["high_52w"]
    assert "change_pct" in summ and "Not live" in idx["note"]
    assert idx["live"] is True  # local mode (see the fixture); public mode is checked in test_empty_store

    lab = c.get("/api/lab").json()
    assert {"groups", "n_events", "windows"} <= set(lab)

    cal = c.get("/api/calibration").json()
    assert cal["available"]
    meta = c.get("/api/plan/meta").json()
    assert meta["rows"] == 180

    plan = c.post("/api/plan", json={"goal_today": 1_000_000, "years": 5, "sip_month1": 10_000, "n_paths": 200}).json()
    assert {"probability", "percentiles", "fixed_rate", "stress", "label"} <= set(plan)


def test_missing_data_returns_503(tmp_path, monkeypatch):
    monkeypatch.setenv("LAKSHYA_STORE_DIR", str(tmp_path / "empty"))
    monkeypatch.setenv("LAKSHYA_MODE", "public")
    c = TestClient(app)
    assert c.get("/api/digest").status_code == 503
    assert c.get("/api/lab").status_code == 503
    assert c.get("/api/indices").status_code == 503
    assert c.get("/api/status").status_code == 200
    assert c.get("/api/indices/live").status_code == 404  # live intraday data is local mode only


def test_live_indices_local_mode(fixture_store, monkeypatch):
    """Local mode serves intraday bars from the (here: synthetic) fetcher; nothing touches the network."""
    from app import routes_market
    from lakshya.ingest.intraday import LiveQuotes
    from tests.test_intraday import fake_fetcher

    monkeypatch.setenv("LAKSHYA_MODE", "local")
    monkeypatch.setenv("LAKSHYA_STORE_DIR", str(fixture_store))
    monkeypatch.setattr(routes_market, "live_quotes", LiveQuotes(fetcher=fake_fetcher))
    c = TestClient(app)
    assert c.get("/api/indices").json()["live"] is True
    d = c.get("/api/indices/live").json()
    ix = d["indices"][0]
    assert ix["symbol"] == "^SYNIDX" and ix["bars"][0]["t"].endswith("09:15")
    assert ix["quote"]["prev_close"] == 100.0 and "delayed" in d["note"]


def test_no_inner_html_in_scripts():
    js = Path(__file__).parent.parent / "app" / "static" / "js"
    for f in js.glob("*.js"):
        assert "innerHTML" not in f.read_text(), f.name
