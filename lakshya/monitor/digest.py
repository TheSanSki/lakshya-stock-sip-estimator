"""Detect unusual moves across the watchlist, attach explanations, and assemble the digest (sections 6.8, 6.9)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from lakshya.monitor.fdr import benjamini_hochberg
from lakshya.monitor.scores import MIN_ABS_AR, VOLUME_FLAG, VOLUME_WINDOW, modified_z, score_fund, score_stock

IST = ZoneInfo("Asia/Kolkata")
BH_Q = 0.10
MAX_EXPLANATIONS = 3
MARKET_CLOSE = time(15, 30)


def returns_matrix(prices: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(daily returns by date x symbol from adj_close, volume by date x symbol)."""
    px = prices.copy()
    px["px"] = px["adj_close"].where(px["adj_close"].notna(), px["close"])
    wide = px.pivot_table(index="date", columns="symbol", values="px", aggfunc="last").sort_index()
    vol = px.pivot_table(index="date", columns="symbol", values="volume", aggfunc="last").sort_index()
    return wide.pct_change(fill_method=None), vol


def detect_stocks(prices: pd.DataFrame, symbols: list[str], benchmark: str, day: str | None = None) -> list[dict]:
    """Score each stock's move on ``day`` (default: the benchmark's latest date). Returns one record per tested stock."""
    rets, vol = returns_matrix(prices)
    if benchmark not in rets.columns:
        raise ValueError(f"benchmark {benchmark} missing from prices")
    day = day or str(rets[benchmark].dropna().index.max())
    tested: list[dict] = []
    for sym in symbols:
        if sym not in rets.columns:
            continue
        pair = rets[[sym, benchmark]].loc[:day].dropna()
        if pair.empty or pair.index[-1] != day:
            continue  # did not trade today
        sc = score_stock(pair[sym].to_numpy(), pair[benchmark].to_numpy())
        if sc is None:
            continue
        v = vol[sym].loc[:day].dropna() if sym in vol.columns else pd.Series(dtype=float)
        volume_m = None
        if len(v) > VOLUME_WINDOW and v.index[-1] == day:
            volume_m = modified_z(v.iloc[-1], v.iloc[-VOLUME_WINDOW - 1 : -1].to_numpy())
        tested.append({"date": day, "symbol": sym, **sc, "volume_M": volume_m})

    if tested:
        passed = benjamini_hochberg([t["p"] for t in tested], q=BH_Q)
        for t, bh in zip(tested, passed, strict=True):
            t["bh_pass"] = bool(bh)
            t["move_alert"] = bool(bh) and abs(t["AR"]) >= MIN_ABS_AR
            t["volume_flag"] = t["volume_M"] is not None and t["volume_M"] >= VOLUME_FLAG
    return tested


def round_record(rec: dict) -> dict:
    out = {}
    for k, v in rec.items():
        if isinstance(v, float | np.floating):
            out[k] = None if not np.isfinite(v) else round(float(v), 6)
        else:
            out[k] = v
    return out


def alert_records(tested: list[dict]) -> list[dict]:
    """Records to store: BH-significant moves of at least 1.5%, plus volume flags (shown, no BH needed)."""
    keep = [t for t in tested if t.get("move_alert") or t.get("volume_flag")]
    return [
        round_record(
            {
                "id": f"{t['date']}:{t['symbol']}",
                **{k: t[k] for k in ("date", "symbol", "r", "r_market", "beta", "AR", "sigma", "z", "p", "bh_pass")},
                "volume_M": t["volume_M"],
                "move_alert": t["move_alert"],
                "volume_flag": t["volume_flag"],
                "explanations": [],
            }
        )
        for t in keep
    ]


def close_ist(day: str) -> datetime:
    return datetime.combine(date.fromisoformat(day), MARKET_CLOSE, tzinfo=IST)


def explanations(symbol: str, day: str, announcements: list[dict], news: list[dict]) -> list[dict]:
    """Announcements and news clusters about ``symbol`` published in the 24 hours before the close on ``day``."""
    end = close_ist(day)
    start = end - timedelta(hours=24)
    items = []
    for a in announcements:
        if a.get("symbol") == symbol:
            items.append(
                {
                    "type": "announcement",
                    "title": a["title"],
                    "link": a["link"],
                    "published_at": a["published_at"],
                    "source": "NSE",
                }
            )
    for n in news:
        if symbol in (n.get("symbols") or []) and n.get("cluster_id", n["id"]) == n["id"]:
            items.append(
                {
                    "type": "news",
                    "title": n["title"],
                    "link": n["link"],
                    "published_at": n["published_at"],
                    "source": n.get("source"),
                    "label": n.get("label"),
                    "score": n.get("score"),
                }
            )
    within = [i for i in items if start < datetime.fromisoformat(i["published_at"]).astimezone(IST) <= end]
    within.sort(key=lambda i: i["published_at"], reverse=True)
    return within[:MAX_EXPLANATIONS]


def fund_scores(navs: dict[str, tuple[str, pd.DataFrame]]) -> list[dict]:
    """{code: (name, DataFrame[date, nav])} -> one record per fund for its latest NAV date."""
    out = []
    for code, (name, df) in navs.items():
        df = df.sort_values("date")
        r = df["nav"].pct_change().dropna().to_numpy()
        sc = score_fund(r)
        rec = {"scheme_code": code, "name": name, "date": str(df["date"].iloc[-1]), "nav": float(df["nav"].iloc[-1])}
        if sc is None:
            rec["note"] = "not enough history"
        else:
            rec.update(round_record(sc))
        out.append(rec)
    return out
