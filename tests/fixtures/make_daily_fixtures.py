"""Generate the SYNTHETIC fixtures for the daily-job end-to-end test. Not real market data.

    python tests/fixtures/make_daily_fixtures.py

Symbols SYNTHA..SYNTHD and index ^SYNIDX are made up. SYNTHA gets a planted ~8-sigma abnormal move and SYNTHB a
volume spike on the last day (2026-12-10).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "daily"
LAST = "2026-12-10"


def main() -> None:
    rng = np.random.default_rng(2026)
    dates = pd.bdate_range(end=LAST, periods=320)
    n = len(dates)
    r_m = rng.normal(0.0004, 0.01, n)
    rows = []
    idx_px = 10_000 * np.cumprod(1 + r_m)
    for d, p in zip(dates, idx_px, strict=True):
        rows.append([d.strftime("%Y-%m-%d"), "^SYNIDX", p, p, p, p, p, 0])
    for sym, beta in (("SYNTHA", 1.1), ("SYNTHB", 0.8), ("SYNTHC", 1.0), ("SYNTHD", 1.3)):
        eps = rng.normal(0, 0.012, n)
        r = 0.0002 + beta * r_m + eps
        vol = rng.lognormal(13, 0.25, n)
        if sym == "SYNTHA":
            r[-1] = beta * r_m[-1] + 0.10  # planted shock, about 8 sigma
        if sym == "SYNTHB":
            vol[-1] = vol[:-1].mean() * 8  # planted volume spike
        px = 500 * np.cumprod(1 + r)
        for d, p, v in zip(dates, px, vol, strict=True):
            rows.append([d.strftime("%Y-%m-%d"), sym, p, p * 1.01, p * 0.99, p, p, int(v)])
    df = pd.DataFrame(rows, columns=["date", "symbol", "open", "high", "low", "close", "adj_close", "volume"])
    df.to_csv(OUT / "prices.csv", index=False, float_format="%.4f")

    nav_dates = pd.bdate_range(end=LAST, periods=300)
    nav = 100 * np.cumprod(1 + rng.normal(0.0003, 0.008, len(nav_dates)))
    payload = {
        "meta": {"scheme_name": "SYNTHETIC INDEX FUND", "fund_house": "SYNTHETIC"},
        "data": [
            {"date": d.strftime("%d-%m-%Y"), "nav": f"{v:.4f}"} for d, v in zip(nav_dates[::-1], nav[::-1], strict=True)
        ],
        "status": "SUCCESS",
    }
    (OUT / "mf" / "900001.json").write_text(json.dumps(payload))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
