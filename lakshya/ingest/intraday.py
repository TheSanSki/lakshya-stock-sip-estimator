"""Intraday index quotes for local mode only: 1-minute bars from Yahoo Finance via yfinance (unofficial).

Used by ``GET /api/indices/live`` when Lakshya runs on the owner's machine (``LAKSHYA_MODE=local``). Nothing here is
written to the store, and the public (Render) app never imports yfinance: the import happens inside the fetch.
Yahoo's intraday data may be delayed by a few minutes, and exchange holidays are not detected (on a holiday the
latest session is shown and the market is reported closed only by the clock).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from datetime import time as dtime
from zoneinfo import ZoneInfo

import pandas as pd

log = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
OPEN, CLOSE = dtime(9, 15), dtime(15, 30)
TTL_OPEN = 60  # seconds between Yahoo fetches while the market is open
TTL_CLOSED = 15 * 60


def market_open(now: datetime) -> bool:
    """NSE/BSE regular session, Monday to Friday 09:15-15:30 IST. Holidays are not known."""
    t = now.astimezone(IST)
    return t.weekday() < 5 and OPEN <= t.time() < CLOSE


def _r(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else round(f, 2)


def parse_minutes(df: pd.DataFrame) -> list[dict]:
    """1-minute OHLC frame (DatetimeIndex) -> bars of the latest session only, times in IST."""
    if df is None or df.empty:
        return []
    df = df.copy()
    df.columns = [str(c).lower() for c in df.columns]
    idx = pd.DatetimeIndex(df.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx
    df.index = idx.tz_convert(IST)
    df = df.dropna(subset=["open", "high", "low", "close"])
    if df.empty:
        return []
    last_day = df.index[-1].date()
    df = df[df.index.date == last_day]
    out = []
    for ts, r in df.iterrows():
        o, h, lo, c = _r(r["open"]), _r(r["high"]), _r(r["low"]), _r(r["close"])
        if None in (o, h, lo, c):
            continue
        out.append({"t": ts.strftime("%Y-%m-%dT%H:%M"), "open": o, "high": h, "low": lo, "close": c})
    return out


def parse_daily(df: pd.DataFrame) -> list[dict]:
    """Daily OHLC frame -> [{date, open, high, low, close}], oldest first."""
    if df is None or df.empty:
        return []
    df = df.copy()
    df.columns = [str(c).lower() for c in df.columns]
    df = df.dropna(subset=["close"])
    return [
        {
            "date": pd.Timestamp(ts).strftime("%Y-%m-%d"),
            "open": _r(r["open"]),
            "high": _r(r["high"]),
            "low": _r(r["low"]),
            "close": _r(r["close"]),
        }
        for ts, r in df.iterrows()
    ]


def build_quote(minutes: list[dict], daily: list[dict]) -> dict | None:
    """Latest price, the session's open/high/low and the change from the previous session's close."""
    if not minutes:
        return None
    session = minutes[-1]["t"][:10]
    prev = [d for d in daily if d["date"] < session]
    prev_close = prev[-1]["close"] if prev else None
    last = minutes[-1]["close"]
    q = {
        "session": session,
        "time": minutes[-1]["t"][11:],
        "last": last,
        "open": minutes[0]["open"],
        "high": max(b["high"] for b in minutes),
        "low": min(b["low"] for b in minutes),
        "prev_close": prev_close,
    }
    if prev_close:
        q["change"] = round(last - prev_close, 2)
        q["change_pct"] = round((last / prev_close - 1) * 100, 2)
    return q


Fetcher = Callable[[list[str]], dict[str, tuple[pd.DataFrame, pd.DataFrame]]]


def yfinance_fetch(symbols: list[str]) -> dict[str, tuple[pd.DataFrame, pd.DataFrame]]:
    """{symbol: (1-minute bars of the last session, last 5 daily bars)}. Index symbols are Yahoo symbols already."""
    import yfinance as yf

    out = {}
    for sym in symbols:
        t = yf.Ticker(sym)
        minutes = t.history(period="1d", interval="1m", auto_adjust=False, actions=False)
        daily = t.history(period="5d", interval="1d", auto_adjust=False, actions=False)
        out[sym] = (minutes, daily)
    return out


@dataclass
class _Entry:
    fetched: float
    data: dict


class LiveQuotes:
    """In-memory cache in front of the fetcher, so any number of open pages cause at most one fetch a minute."""

    def __init__(self, fetcher: Fetcher | None = None, clock: Callable[[], float] = time.time) -> None:
        self.fetcher = fetcher or yfinance_fetch
        self.clock = clock
        self._lock = threading.Lock()
        self._entry: _Entry | None = None

    def get(self, symbols: list[str], names: dict[str, str]) -> dict:
        now = self.clock()
        is_open = market_open(datetime.fromtimestamp(now, IST))
        ttl = TTL_OPEN if is_open else TTL_CLOSED
        with self._lock:
            e = self._entry
            if e is None or now - e.fetched >= ttl or e.data.get("_symbols") != symbols:
                raw = self.fetcher(symbols)
                indices = []
                for sym in symbols:
                    minutes_df, daily_df = raw.get(sym, (None, None))
                    minutes = parse_minutes(minutes_df)
                    quote = build_quote(minutes, parse_daily(daily_df))
                    if quote is None:
                        log.warning("no intraday bars for %s", sym)
                        continue
                    indices.append({"symbol": sym, "name": names.get(sym, sym), "quote": quote, "bars": minutes})
                if not indices:
                    raise RuntimeError("Yahoo Finance returned no intraday bars")
                e = self._entry = _Entry(now, {"_symbols": symbols, "indices": indices})
        return {
            "indices": e.data["indices"],
            "market_open": is_open,
            "fetched_at": datetime.fromtimestamp(e.fetched, IST).isoformat(timespec="seconds"),
            "poll_seconds": 30 if is_open else 300,
        }
