"""Monthly SIP simulation over bootstrapped history (sections 6.4 and 6.6).

``table`` is an (n_rows, 3) array of monthly simple rates: equity return, debt return, inflation.
``idx`` is an (N, T) array of row indices into ``table`` (from the stationary bootstrap, or any fixed sequence).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from lakshya.planner.bootstrap import stationary_indices
from lakshya.planner.tax import DEFAULT_SLAB_RATE, total_tax

PERCENTILES = (10, 25, 50, 75, 90)
CAUTIOUS_HAIRCUT = math.log(1.02) / 12
FIXED_RATE_RETURN = 0.12
FIXED_RATE_INFLATION = 0.06
STRESS_MONTHS = 24


@dataclass(frozen=True)
class Plan:
    goal_today: float
    years: int
    sip_month1: float
    step_up: float = 0.0
    w_equity: float = 0.7
    current_corpus: float = 0.0
    slab_rate: float = DEFAULT_SLAB_RATE
    cautious: bool = False
    seed: int = 42
    n_paths: int = 10_000

    @property
    def months(self) -> int:
        return 12 * self.years


def sip_schedule(sip_month1: float, step_up: float, months: int) -> np.ndarray:
    """SIP_t = sip_month1 * (1 + step_up) ** floor(t / 12)."""
    t = np.arange(months)
    return sip_month1 * (1.0 + step_up) ** (t // 12)


def prepare_table(table: np.ndarray, cautious: bool) -> np.ndarray:
    table = np.asarray(table, dtype=float)
    if not cautious:
        return table
    out = table.copy()
    out[:, 0] = np.expm1(np.log1p(out[:, 0]) - CAUTIOUS_HAIRCUT)
    return out


@dataclass
class SimResult:
    real_final: np.ndarray  # (N,) after-tax value at the goal date, in today's rupees
    year_end_real: np.ndarray  # (N, years) after-tax-if-redeemed value at each year-end, today's rupees
    invested_total: float
    final_E: np.ndarray
    final_D: np.ndarray


def simulate(table: np.ndarray, idx: np.ndarray, plan: Plan, *, rebalance: bool = True) -> SimResult:
    """Contributions at the start of each month, growth, inflation, annual rebalance; tax at the end."""
    tbl = prepare_table(table, plan.cautious)
    n, months = idx.shape
    w_e, w_d = plan.w_equity, 1.0 - plan.w_equity
    sip = sip_schedule(plan.sip_month1, plan.step_up, months)

    E = np.full(n, w_e * plan.current_corpus)
    D = np.full(n, w_d * plan.current_corpus)
    basis_E = E.copy()
    basis_D = D.copy()
    deflator = np.ones(n)
    years = months // 12
    year_end = np.empty((n, years))

    for t in range(months):
        rows = idx[:, t]
        E += w_e * sip[t]
        D += w_d * sip[t]
        basis_E += w_e * sip[t]
        basis_D += w_d * sip[t]
        E *= 1.0 + tbl[rows, 0]
        D *= 1.0 + tbl[rows, 1]
        deflator *= 1.0 + tbl[rows, 2]
        if (t + 1) % 12 == 0:
            if rebalance:
                total = E + D
                target_E = w_e * total
                move = target_E - E  # >0: debt -> equity
                # The side that sells keeps a proportional share of its basis; the buyer adds the amount at cost.
                sell_E = np.maximum(-move, 0.0)
                sell_D = np.maximum(move, 0.0)
                with np.errstate(divide="ignore", invalid="ignore"):
                    frac_E = np.where(E > 0, sell_E / E, 0.0)
                    frac_D = np.where(D > 0, sell_D / D, 0.0)
                basis_E = basis_E * (1 - frac_E) + sell_D
                basis_D = basis_D * (1 - frac_D) + sell_E
                E = target_E
                D = total - target_E
            y = (t + 1) // 12 - 1
            tax = total_tax(E, D, basis_E, basis_D, plan.slab_rate)
            year_end[:, y] = (E + D - tax) / deflator

    tax = total_tax(E, D, basis_E, basis_D, plan.slab_rate)
    real_final = (E + D - tax) / deflator
    return SimResult(
        real_final=real_final,
        year_end_real=year_end,
        invested_total=float(plan.current_corpus + sip.sum()),
        final_E=E,
        final_D=D,
    )


def worst_window(table: np.ndarray, length: int = STRESS_MONTHS) -> tuple[int, float]:
    """Start row of the contiguous ``length``-month window with the lowest cumulative equity return."""
    r = np.log1p(np.asarray(table)[:, 0])
    if len(r) < length:
        raise ValueError("not enough history for the stress window")
    csum = np.concatenate([[0.0], np.cumsum(r)])
    sums = csum[length:] - csum[:-length]
    start = int(np.argmin(sums))
    return start, float(np.expm1(sums[start]))


def stress_indices(
    idx: np.ndarray, table: np.ndarray, length: int = STRESS_MONTHS
) -> tuple[np.ndarray, int, int, float]:
    """Overwrite the last ``length`` months of every path with the worst historical window (all columns).

    For plans shorter than ``length`` months, the worst window of the plan's own length is used.
    """
    length = min(length, idx.shape[1])
    start, cum = worst_window(table, length)
    out = idx.copy()
    out[:, -length:] = np.arange(start, start + length, dtype=idx.dtype)
    return out, start, length, cum


def fixed_rate_path(plan: Plan) -> list[float]:
    """Year-end values, in today's rupees, at a constant 12% p.a. nominal with 6% inflation, no tax."""
    r = (1 + FIXED_RATE_RETURN) ** (1 / 12) - 1
    i = (1 + FIXED_RATE_INFLATION) ** (1 / 12) - 1
    sip = sip_schedule(plan.sip_month1, plan.step_up, plan.months)
    value, deflator, out = plan.current_corpus, 1.0, []
    for t in range(plan.months):
        value = (value + sip[t]) * (1 + r)
        deflator *= 1 + i
        if (t + 1) % 12 == 0:
            out.append(value / deflator)
    return out


def sample_indices(n_rows: int, plan: Plan, block_length: float) -> np.ndarray:
    rng = np.random.default_rng(plan.seed)
    return stationary_indices(n_rows, plan.n_paths, plan.months, block_length, rng)


def run_plan(table: np.ndarray, plan: Plan, block_length: float, months_labels: list[str] | None = None) -> dict:
    """Everything the Plan page needs: probability, fan, invested, fixed-rate comparison and the stress test."""
    idx = sample_indices(len(table), plan, block_length)
    res = simulate(table, idx, plan)
    pct = np.percentile(res.year_end_real, PERCENTILES, axis=0)

    s_idx, s_start, s_len, s_cum = stress_indices(idx, table)
    stress = simulate(table, s_idx, plan)
    window = {"start_row": s_start, "months": s_len, "equity_cumulative_return": round(s_cum, 4)}
    if months_labels:
        window["start_month"] = months_labels[s_start]
        window["end_month"] = months_labels[s_start + s_len - 1]

    return {
        "probability": float(np.mean(res.real_final >= plan.goal_today)),
        "n_paths": int(idx.shape[0]),
        "years": list(range(1, plan.years + 1)),
        "percentiles": {f"p{p}": [round(float(v), 2) for v in row] for p, row in zip(PERCENTILES, pct, strict=True)},
        "final_percentiles": {
            f"p{p}": round(float(v), 2)
            for p, v in zip(PERCENTILES, np.percentile(res.real_final, PERCENTILES), strict=True)
        },
        "invested_total": round(res.invested_total, 2),
        "fixed_rate": {
            "label": "What a typical fixed-rate calculator would say",
            "assumptions": "12% a year return, 6% a year inflation, no tax",
            "values": [round(v, 2) for v in fixed_rate_path(plan)],
        },
        "stress": {"probability": float(np.mean(stress.real_final >= plan.goal_today)), "window": window},
    }
