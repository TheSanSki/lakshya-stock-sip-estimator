"""Market overview API: end-of-day NIFTY 50 / BSE SENSEX bars written by the daily job. Read-only.

These are daily bars (Yahoo Finance via yfinance, unofficial), refreshed once each weekday evening. Not live prices.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from lakshya import store
from lakshya.config import INDEX_NAMES, get_settings, load_watchlist

router = APIRouter(prefix="/api")
YEAR = 252


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else round(f, 2)  # NaN -> None


def summarise(bars) -> dict:
    last, prev = bars[-1], (bars[-2] if len(bars) > 1 else None)
    year = bars[-YEAR:]
    out = {
        "date": last["date"],
        "open": last["open"],
        "high": last["high"],
        "low": last["low"],
        "close": last["close"],
        "prev_close": prev["close"] if prev else None,
        "high_52w": max(b["high"] for b in year if b["high"] is not None),
        "low_52w": min(b["low"] for b in year if b["low"] is not None),
    }
    if prev and prev["close"]:
        out["change"] = round(last["close"] - prev["close"], 2)
        out["change_pct"] = round((last["close"] / prev["close"] - 1) * 100, 2)
    return out


@router.get("/indices")
def indices() -> dict:
    s = get_settings()
    wanted = load_watchlist(s).indices
    prices = store.read_prices(s.store_dir)
    status = store.read_status(s.store_dir)["sources"].get("prices", {})
    result = []
    for sym in wanted:
        part = prices[prices["symbol"] == sym].sort_values("date")
        bars = []
        for r in part.itertuples(index=False):
            o, h, lo, c = _num(r.open), _num(r.high), _num(r.low), _num(r.close)
            if None in (o, h, lo, c):
                continue
            bars.append({"date": r.date, "open": o, "high": h, "low": lo, "close": c})  # indices have no traded volume
        if not bars:
            continue
        result.append({"symbol": sym, "name": INDEX_NAMES.get(sym, sym), "summary": summarise(bars), "bars": bars})
    if not result:
        raise HTTPException(status_code=503, detail="No index prices yet: the daily job has not fetched them.")
    return {
        "indices": result,
        "last_updated": status.get("last_success"),
        "stale": not status.get("ok", False),
        "note": "End-of-day data from Yahoo Finance via yfinance (unofficial), refreshed after market close on weekdays. Not live.",
    }
