"""Calibration: simulated 10-90% band vs every real historical 10-year SIP outcome (section 6.7)."""

from __future__ import annotations

import numpy as np

from lakshya.planner.simulate import Plan, sample_indices, simulate

WINDOW = 120
SIP = 10_000.0
W_EQUITY = 0.7


def calibration(
    table: np.ndarray, months: list[str], block_length: float, n_paths: int = 10_000, seed: int = 7
) -> dict:
    n = len(table)
    plan = Plan(goal_today=1.0, years=WINDOW // 12, sip_month1=SIP, w_equity=W_EQUITY, n_paths=n_paths, seed=seed)
    if n < WINDOW:
        return {"available": False, "reason": f"need {WINDOW} months of data, have {n}"}

    starts = np.arange(0, n - WINDOW + 1)
    real_idx = starts[:, None] + np.arange(WINDOW)[None, :]
    real = simulate(table, real_idx.astype(np.int32), plan)
    real_per_rupee = real.real_final / real.invested_total

    sim = simulate(table, sample_indices(n, plan, block_length), plan)
    sim_per_rupee = sim.real_final / sim.invested_total
    p10, p50, p90 = np.percentile(sim_per_rupee, [10, 50, 90])
    inside = (real_per_rupee >= p10) & (real_per_rupee <= p90)

    lo = float(min(real_per_rupee.min(), np.percentile(sim_per_rupee, 1)))
    hi = float(max(real_per_rupee.max(), np.percentile(sim_per_rupee, 99)))
    edges = np.linspace(lo, hi, 21)
    real_hist, _ = np.histogram(real_per_rupee, bins=edges)
    sim_hist, _ = np.histogram(np.clip(sim_per_rupee, lo, hi), bins=edges)

    return {
        "available": True,
        "plan": "Rs 10,000 a month for 10 years, 70% equity / 30% debt, rebalanced yearly, after illustrative tax",
        "measure": "real (inflation-adjusted) final value per rupee invested",
        "n_windows": int(len(starts)),
        "first_start": months[0],
        "last_start": months[int(starts[-1])],
        "real_outcomes": [
            {"start": months[int(s)], "value": round(float(v), 4)} for s, v in zip(starts, real_per_rupee, strict=True)
        ],
        "simulated": {"p10": round(float(p10), 4), "p50": round(float(p50), 4), "p90": round(float(p90), 4)},
        "share_inside_band": round(float(inside.mean()), 4),
        "histogram": {
            "edges": [round(float(e), 4) for e in edges],
            "real_counts": real_hist.tolist(),
            "simulated_share": [round(float(c) / len(sim_per_rupee), 4) for c in sim_hist],
        },
        "note": (
            "Overlapping 10-year windows share most of their months, so they are not independent, "
            "and the real sample is small. Expect about 80% inside the band, give or take a lot."
        ),
    }
