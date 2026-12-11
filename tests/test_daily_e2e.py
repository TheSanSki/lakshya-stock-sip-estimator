"""Run the full daily job on recorded SYNTHETIC fixtures in a temp directory and check every output file."""

import shutil
from pathlib import Path

import pytest

from lakshya import store
from lakshya.jobs import daily

FIX = Path(__file__).parent / "fixtures" / "daily"


@pytest.fixture
def local_env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    shutil.copy(FIX / "config.toml", home / "config.toml")
    monkeypatch.setenv("LAKSHYA_HOME", str(home))
    monkeypatch.setenv("LAKSHYA_CONFIG_DIR", str(FIX / "config"))
    monkeypatch.setenv("LAKSHYA_RAW_DIR", str(FIX / "raw"))
    monkeypatch.setenv("LAKSHYA_MODE", "public")
    monkeypatch.delenv("LAKSHYA_STORE_DIR", raising=False)
    # No network in tests: the FinBERT model is exercised only by the slow test.
    monkeypatch.setattr("lakshya.news.sentiment.available", lambda: False)
    return home


def test_daily_job_end_to_end(local_env):
    code = daily.main(["--local", "--fixtures", str(FIX), "--today", "2026-12-10"])
    st = local_env / "store"
    assert code == 0, store.read_status(st)
    assert sorted(p.name for p in (st / "prices").glob("*.csv"))[-1] == "2026-12.csv"
    assert (st / "announcements" / "2026-12.jsonl").exists()
    alerts = store.read_jsonl(st / "alerts" / "2026-12.jsonl")
    syn_a = next(a for a in alerts if a["symbol"] == "SYNTHA")
    assert syn_a["move_alert"] and syn_a["explanations"][0]["type"] == "announcement"
    dig = store.read_json(st / "digest" / "latest.json")
    assert dig["date"] == "2026-12-10" and dig["tested"] == 4
    assert [a["symbol"] for a in dig["alerts"]] == ["SYNTHA"]
    assert dig["funds"][0]["name"] == "SYNTHETIC INDEX FUND"
    assert {a["symbol"] for a in dig["announcements"]} == {"SYNTHA", "SYNTHC"}

    news = store.read_jsonl(st / "news" / "2026-12.jsonl")
    assert {tuple(n["symbols"]) for n in news} == {("SYNTHA",), ("SYNTHB",)}  # the unrelated headline is dropped
    alpha = [n for n in news if n["symbols"] == ["SYNTHA"]]
    assert len(alpha) == 2 and len({n["cluster_id"] for n in alpha}) == 1  # ET + Google News copy = one story
    rep = next(n for n in alpha if n["id"] == n["cluster_id"])
    assert rep["source"] == "Synthetic Mint"  # earliest headline represents the cluster; publisher credited
    assert all("description" not in n and "body" not in n for n in news)
    bravo = next(n for n in news if n["symbols"] == ["SYNTHB"])
    assert bravo["lex_score"] < 0  # (0 pos - 2 neg) / 3
    assert set(news[0]) >= {"id", "published_at", "source", "title", "link", "symbols", "cluster_id", "score", "label"}
    assert any(e["type"] == "news" for e in syn_a["explanations"])
    status = store.read_status(st)["sources"]
    assert all(status[k]["ok"] for k in ("prices", "funds", "announcements", "news", "alerts", "lab", "digest"))

    lab = store.read_json(st / "lab" / "summary.json")
    assert "groups" in lab and lab["n_events"] >= 0
    goals = dig["goals"]["goals"]
    assert goals[0]["name"] == "SYNTHETIC goal" and goals[0]["corpus"] > 0 and 0 <= goals[0]["probability"] <= 1

    # second run is idempotent (dedupe) and still succeeds
    assert daily.main(["--local", "--fixtures", str(FIX), "--today", "2026-12-10"]) == 0
    assert len(store.read_jsonl(st / "alerts" / "2026-12.jsonl")) == len(alerts)


def test_failed_source_marks_stale_and_exits_nonzero(local_env, tmp_path):
    broken = tmp_path / "broken"
    shutil.copytree(FIX, broken)
    for f in (broken / "feeds").iterdir():
        f.unlink()
    code = daily.main(["--local", "--fixtures", str(broken), "--today", "2026-12-10"])
    assert code == 1
    st = local_env / "store"
    assert store.read_status(st)["sources"]["announcements"]["ok"] is False
    dig = store.read_json(st / "digest" / "latest.json")
    assert dig["stale"]["announcements"] is True


def test_open_session_date():
    from datetime import datetime

    from lakshya.ingest.intraday import IST
    from lakshya.jobs.daily import open_session_date

    assert open_session_date(datetime(2026, 12, 11, 10, 40, tzinfo=IST)) == "2026-12-11"  # Friday, trading
    assert open_session_date(datetime(2026, 12, 11, 15, 59, tzinfo=IST)) == "2026-12-11"
    assert open_session_date(datetime(2026, 12, 11, 16, 0, tzinfo=IST)) is None  # closed: today's bar is final
    assert open_session_date(datetime(2026, 12, 12, 10, 0, tzinfo=IST)) is None  # Saturday


def test_prices_step_skips_unfinished_session(tmp_path, monkeypatch):
    import pandas as pd

    from lakshya.config import Watchlist, get_settings
    from lakshya.jobs import daily

    class Provider:
        def daily_bars(self, symbols, start, end):
            rows = [(d, s) for d in ("2026-12-10", "2026-12-11") for s in symbols]
            return pd.DataFrame(
                [
                    {
                        "date": d,
                        "symbol": s,
                        "open": 1.0,
                        "high": 1.0,
                        "low": 1.0,
                        "close": 1.0,
                        "adj_close": 1.0,
                        "volume": 1.0,
                    }
                    for d, s in rows
                ]
            )

    monkeypatch.setenv("LAKSHYA_STORE_DIR", str(tmp_path))
    ctx = daily.Context(
        get_settings(),
        Watchlist(stocks=["AAA"], benchmark="^NSEI", indices=[]),
        Provider(),
        lambda url: b"",
        __import__("datetime").date(2026, 12, 11),
        {},
    )
    ctx.open_session = "2026-12-11"
    daily.step_prices(ctx)
    stored = daily.store.read_prices(tmp_path)
    assert set(stored["date"]) == {"2026-12-10"}
