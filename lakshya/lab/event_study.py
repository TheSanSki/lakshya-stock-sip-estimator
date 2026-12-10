"""Insights lab: does headline tone (or an NSE announcement) precede abnormal returns? (section 6.11)

Events: one per (symbol, trading day, group). Groups: positive / negative headline clusters (|score| >= 0.5) and NSE
announcements by feed type. Day 0 = the first trading day whose close (15:30 IST) is after publication.
Market model on trading days [-250, -30]; CAR over [0, +1] and [-1, +5]; placebo CAR over [-10, -2];
cross-sectional t-test; permutation test with 2,000 draws of random non-event dates per symbol.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from lakshya import store

IST = ZoneInfo("Asia/Kolkata")
CLOSE = time(15, 30)
EST_START, EST_END = -250, -30
EVT_START, EVT_END = -1, 5
PLACEBO = (-10, -2)
MAIN = (0, 1)
WIDE = (-1, 5)
MIN_EVENTS = 50
N_PERM = 2000
SCORE_THRESHOLD = 0.5


@dataclass
class SymbolSeries:
    dates: list[str]  # trading days, ascending
    r: np.ndarray  # stock returns
    rm: np.ndarray  # market returns


def build_series(prices: pd.DataFrame, symbols: list[str], benchmark: str) -> dict[str, SymbolSeries]:
    px = prices.copy()
    px["px"] = px["adj_close"].where(px["adj_close"].notna(), px["close"])
    wide = px.pivot_table(index="date", columns="symbol", values="px", aggfunc="last").sort_index()
    rets = wide.pct_change(fill_method=None)
    out = {}
    if benchmark not in rets.columns:
        return out
    for s in symbols:
        if s not in rets.columns:
            continue
        pair = rets[[s, benchmark]].dropna()
        out[s] = SymbolSeries(list(pair.index), pair[s].to_numpy(), pair[benchmark].to_numpy())
    return out


def day0_index(series: SymbolSeries, published_at: str) -> int | None:
    """Index of the first trading day whose 15:30 IST close is after ``published_at``."""
    ts = datetime.fromisoformat(published_at).astimezone(IST)
    for i, d in enumerate(series.dates):
        if datetime.combine(datetime.fromisoformat(d).date(), CLOSE, tzinfo=IST) > ts:
            return i
    return None


def abnormal_window(series: SymbolSeries, t0: int) -> np.ndarray | None:
    """AR for days PLACEBO[0] .. EVT_END around t0 using a market model fitted on [EST_START, EST_END]."""
    lo, hi = t0 + EST_START, t0 + EST_END
    if lo < 0 or t0 + EVT_END >= len(series.r):
        return None
    x, y = series.rm[lo : hi + 1], series.r[lo : hi + 1]
    xm, ym = x.mean(), y.mean()
    var = ((x - xm) ** 2).sum()
    beta = 0.0 if var == 0 else ((x - xm) * (y - ym)).sum() / var
    alpha = ym - beta * xm
    w = slice(t0 + PLACEBO[0], t0 + EVT_END + 1)
    return series.r[w] - (alpha + beta * series.rm[w])


def car(ar: np.ndarray, window: tuple[int, int]) -> float:
    """CAR over [a, b] where ``ar`` starts at day PLACEBO[0]."""
    a, b = window
    return float(ar[a - PLACEBO[0] : b - PLACEBO[0] + 1].sum())


def events_from_records(news: list[dict], announcements: list[dict], symbols: set[str]) -> list[dict]:
    ev = []
    for n in news:
        if n.get("cluster_id", n["id"]) != n["id"] or n.get("score") is None:
            continue
        if abs(n["score"]) < SCORE_THRESHOLD:
            continue
        group = "positive headline" if n["score"] > 0 else "negative headline"
        for s in n.get("symbols") or []:
            if s in symbols:
                ev.append({"symbol": s, "published_at": n["published_at"], "group": group})
    for a in announcements:
        if a.get("symbol") in symbols:
            ev.append(
                {
                    "symbol": a["symbol"],
                    "published_at": a["published_at"],
                    "group": f"NSE: {a.get('feed', 'announcement')}",
                }
            )
    return ev


def t_test(x: np.ndarray) -> tuple[float | None, float | None]:
    n = len(x)
    if n < 2:
        return None, None
    sd = x.std(ddof=1)
    if sd == 0:
        return None, None
    t = float(x.mean() / (sd / math.sqrt(n)))
    try:
        from scipy.stats import t as student_t

        p = float(2 * student_t.sf(abs(t), n - 1))
    except ImportError:  # normal approximation
        p = math.erfc(abs(t) / math.sqrt(2))
    return t, p


def placed_events(events: list[dict], series: dict[str, SymbolSeries]) -> list[dict]:
    """Map events to day-0 indices, keep one per (symbol, day 0, group), and compute their abnormal returns."""
    seen, out = set(), []
    for e in events:
        s = series.get(e["symbol"])
        if s is None:
            continue
        t0 = day0_index(s, e["published_at"])
        if t0 is None:
            continue
        key = (e["symbol"], t0, e["group"])
        if key in seen:
            continue
        seen.add(key)
        ar = abnormal_window(s, t0)
        if ar is None:
            continue
        out.append({**e, "t0": t0, "day0": s.dates[t0], "ar": ar})
    return out


def null_cars(series: dict[str, SymbolSeries], event_days: dict[str, set[int]]) -> dict[str, np.ndarray]:
    """CAR[0,+1] on every valid non-event day, per symbol (the permutation pool)."""
    pools = {}
    for sym, s in series.items():
        busy = event_days.get(sym, set())
        vals = []
        for t0 in range(-EST_START, len(s.r) - EVT_END):
            if any(abs(t0 - b) <= EVT_END for b in busy):
                continue
            ar = abnormal_window(s, t0)
            if ar is not None:
                vals.append(car(ar, MAIN))
        pools[sym] = np.asarray(vals)
    return pools


def permutation_p(group_events: list[dict], pools: dict[str, np.ndarray], observed: float, rng) -> float | None:
    """Two-sided: share of random-date means at least as extreme as the observed mean CAR[0,+1]."""
    draws = []
    for e in group_events:
        pool = pools.get(e["symbol"])
        if pool is None or len(pool) == 0:
            return None
        draws.append(pool[rng.integers(0, len(pool), N_PERM)])
    means = np.mean(np.vstack(draws), axis=0)
    return float((1 + np.sum(np.abs(means) >= abs(observed))) / (N_PERM + 1))


def study(events: list[dict], series: dict[str, SymbolSeries], seed: int = 0) -> dict:
    placed = placed_events(events, series)
    by_group: dict[str, list[dict]] = defaultdict(list)
    for e in placed:
        by_group[e["group"]].append(e)
    event_days: dict[str, set[int]] = defaultdict(set)
    for e in placed:
        event_days[e["symbol"]].add(e["t0"])
    pools = null_cars(series, event_days) if placed else {}
    rng = np.random.default_rng(seed)
    days = list(range(EVT_START, EVT_END + 1))
    groups = []
    for name, evs in sorted(by_group.items()):
        n = len(evs)
        main = np.array([car(e["ar"], MAIN) for e in evs])
        wide = np.array([car(e["ar"], WIDE) for e in evs])
        plac = np.array([car(e["ar"], PLACEBO) for e in evs])
        g = {"group": name, "n": n, "enough": n >= MIN_EVENTS, "min_events": MIN_EVENTS}
        if n >= 2:
            cum = np.array([np.cumsum(e["ar"][EVT_START - PLACEBO[0] :]) for e in evs])  # days -1..+5
            se = cum.std(axis=0, ddof=1) / math.sqrt(n)
            t_main, p_main = t_test(main)
            t_pl, p_pl = t_test(plac)
            g.update(
                {
                    "car_0_1": float(main.mean()),
                    "car_m1_5": float(wide.mean()),
                    "t_0_1": t_main,
                    "p_t_0_1": p_main,
                    "placebo_car": float(plac.mean()),
                    "placebo_p": p_pl,
                    "permutation_p": permutation_p(evs, pools, float(main.mean()), rng),
                    "curve": {
                        "days": days,
                        "mean": [float(v) for v in cum.mean(axis=0)],
                        "lo": [float(v) for v in cum.mean(axis=0) - 1.96 * se],
                        "hi": [float(v) for v in cum.mean(axis=0) + 1.96 * se],
                    },
                }
            )
        g["sentence"] = sentence(g)
        groups.append(g)
    return {
        "groups": groups,
        "n_events": len(placed),
        "windows": {"estimation": [EST_START, EST_END], "event": [EVT_START, EVT_END], "placebo": list(PLACEBO)},
    }


def sentence(g: dict) -> str:
    if not g["enough"]:
        return f"Collecting data: {g['n']} of {MIN_EVENTS} events."
    pct = g["car_0_1"] * 100
    p = g.get("permutation_p")
    if p is not None and p < 0.05:
        dirn = "higher" if pct > 0 else "lower"
        return (
            f"Across {g['n']} events, returns on days 0 to +1 averaged {abs(pct):.2f}% {dirn} than the market model "
            f"expected (permutation p = {p:.3f}). This is a past association on a small, self-selected sample, not a forecast."
        )
    return (
        f"Across {g['n']} events, no clear effect: returns on days 0 to +1 averaged {pct:+.2f}% versus the market model "
        f"(permutation p = {p:.3f})."
        if p is not None
        else f"Across {g['n']} events, no permutation test was possible."
    )


def update_lab(store_dir, watchlist) -> str:
    prices = store.read_prices(store_dir)
    if prices.empty:
        raise RuntimeError("no stored prices")
    series = build_series(prices, watchlist.stocks, watchlist.benchmark)
    news = store.read_partitioned(store_dir / "news")
    anns = store.read_partitioned(store_dir / "announcements")
    events = events_from_records(news, anns, set(watchlist.stocks))
    summary = study(events, series)
    summary["generated_at"] = store.now_utc()
    summary["data_from"] = str(prices["date"].min())
    summary["data_to"] = str(prices["date"].max())
    store.write_json(store_dir / "lab" / "summary.json", summary)
    return f"{summary['n_events']} usable events in {len(summary['groups'])} groups"
