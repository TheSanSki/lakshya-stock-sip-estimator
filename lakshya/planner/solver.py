"""Goal solver: the first-month SIP that reaches a target success probability (section 6.5)."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from lakshya.planner.simulate import Plan, sample_indices, simulate

TOLERANCE = 0.005
MAX_ITER = 20


def required_sip(table: np.ndarray, plan: Plan, block_length: float, target_prob: float = 0.8) -> dict:
    """Bisection on sip_month1 in [0, goal_today] with common random numbers (one set of sampled indices)."""
    idx = sample_indices(len(table), plan, block_length)

    def prob(sip: float) -> float:
        return float(np.mean(simulate(table, idx, replace(plan, sip_month1=sip)).real_final >= plan.goal_today))

    lo, hi = 0.0, float(plan.goal_today)
    p_hi = prob(hi)
    if p_hi < target_prob:
        return {"reachable": False, "sip_month1": None, "probability": p_hi, "iterations": 0}
    p_lo = prob(lo)
    if p_lo >= target_prob:
        return {"reachable": True, "sip_month1": 0.0, "probability": p_lo, "iterations": 0}

    best, best_p, it = hi, p_hi, 0
    for it in range(1, MAX_ITER + 1):  # noqa: B007
        mid = (lo + hi) / 2
        p = prob(mid)
        if p >= target_prob:
            hi, best, best_p = mid, mid, p
        else:
            lo = mid
        if abs(p - target_prob) <= TOLERANCE:
            best, best_p = mid, p
            break
    return {"reachable": True, "sip_month1": round(best, 0), "probability": best_p, "iterations": it}
