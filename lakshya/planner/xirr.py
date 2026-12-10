"""XIRR: annualised internal rate of return for dated cash flows (section 6.1)."""

from __future__ import annotations

from datetime import date


def _npv(rate: float, flows: list[tuple[float, float]]) -> float:
    return sum(a / (1 + rate) ** t for t, a in flows)


def _dnpv(rate: float, flows: list[tuple[float, float]]) -> float:
    return sum(-t * a / (1 + rate) ** (t + 1) for t, a in flows)


def xirr(cashflows: list[tuple[date, float]], guess: float = 0.1, tol: float = 1e-10) -> float:
    """Newton's method on NPV with day-count/365; bisection on [-0.99, 10] if Newton fails within 50 iterations."""
    if not cashflows:
        raise ValueError("no cash flows")
    amounts = [a for _, a in cashflows]
    if all(a >= 0 for a in amounts) or all(a <= 0 for a in amounts):
        raise ValueError("cash flows must contain both positive and negative amounts")
    d0 = min(d for d, _ in cashflows)
    flows = [((d - d0).days / 365.0, float(a)) for d, a in cashflows]

    rate = guess
    for _ in range(50):
        f = _npv(rate, flows)
        df = _dnpv(rate, flows)
        if df == 0 or rate <= -1:
            break
        new = rate - f / df
        if new <= -1:
            break
        if abs(new - rate) < tol:
            return new
        rate = new

    lo, hi = -0.99, 10.0
    f_lo, f_hi = _npv(lo, flows), _npv(hi, flows)
    if f_lo * f_hi > 0:
        raise ValueError("XIRR not bracketed in [-0.99, 10]")
    for _ in range(300):
        mid = (lo + hi) / 2
        f_mid = _npv(mid, flows)
        if abs(f_mid) < 1e-9 or hi - lo < tol:
            return mid
        if f_lo * f_mid < 0:
            hi = mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2
