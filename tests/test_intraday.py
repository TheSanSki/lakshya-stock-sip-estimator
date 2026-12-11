"""Local-mode intraday quotes, on synthetic bars (no network)."""

from datetime import datetime

import pandas as pd
import pytest

from lakshya.ingest.intraday import IST, LiveQuotes, build_quote, market_open, parse_daily, parse_minutes


def minutes_frame(day="2026-12-11", n=5, start=100.0, tz="Asia/Kolkata"):
    idx = pd.date_range(f"{day} 09:15", periods=n, freq="1min", tz=tz)
    closes = [start + i for i in range(n)]
    return pd.DataFrame(
        {"Open": closes, "High": [c + 0.5 for c in closes], "Low": [c - 0.5 for c in closes], "Close": closes},
        index=idx,
    )


def daily_frame():
    idx = pd.DatetimeIndex(["2026-12-09", "2026-12-10", "2026-12-11"]).tz_localize("Asia/Kolkata")
    return pd.DataFrame(
        {"Open": [98, 99, 100], "High": [99, 101, 105], "Low": [97, 98, 99], "Close": [99.0, 100.0, 103.0]}, index=idx
    )


def fake_fetcher(symbols):
    return {s: (minutes_frame(), daily_frame()) for s in symbols}


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("2026-12-11 09:14", False),
        ("2026-12-11 09:15", True),
        ("2026-12-11 15:29", True),
        ("2026-12-11 15:30", False),
        ("2026-12-12 11:00", False),  # Saturday
    ],
)
def test_market_open(when, expected):
    assert market_open(datetime.fromisoformat(when).replace(tzinfo=IST)) is expected


def test_parse_minutes_keeps_latest_session_in_ist():
    old = minutes_frame(day="2026-12-10", n=3)
    utc = minutes_frame(n=4, tz="UTC")  # 09:15 UTC is 14:45 IST
    bars = parse_minutes(pd.concat([old.tz_convert("UTC"), utc]))
    assert [b["t"] for b in bars] == [f"2026-12-11T14:{m}" for m in (45, 46, 47, 48)]
    assert bars[0] == {"t": "2026-12-11T14:45", "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0}


def test_quote_uses_previous_session_close():
    q = build_quote(parse_minutes(minutes_frame()), parse_daily(daily_frame()))
    assert q["session"] == "2026-12-11" and q["time"] == "09:19"
    assert q["last"] == 104.0 and q["open"] == 100.0 and q["high"] == 104.5 and q["low"] == 99.5
    assert q["prev_close"] == 100.0 and q["change"] == 4.0 and q["change_pct"] == 4.0
    assert build_quote([], []) is None


def test_cache_fetches_at_most_once_a_minute_while_open():
    calls = []
    now = [datetime(2026, 12, 11, 10, 0, tzinfo=IST).timestamp()]

    def fetcher(symbols):
        calls.append(symbols)
        return fake_fetcher(symbols)

    lq = LiveQuotes(fetcher=fetcher, clock=lambda: now[0])
    d = lq.get(["^NSEI"], {"^NSEI": "NIFTY 50"})
    assert d["market_open"] and d["poll_seconds"] == 30 and d["indices"][0]["name"] == "NIFTY 50"
    now[0] += 30
    lq.get(["^NSEI"], {})
    assert len(calls) == 1
    now[0] += 31
    lq.get(["^NSEI"], {})
    assert len(calls) == 2


def test_empty_fetch_raises():
    lq = LiveQuotes(fetcher=lambda symbols: {s: (pd.DataFrame(), pd.DataFrame()) for s in symbols})
    with pytest.raises(RuntimeError):
        lq.get(["^NSEI"], {})
