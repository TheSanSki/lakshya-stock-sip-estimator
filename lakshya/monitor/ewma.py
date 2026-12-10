"""RiskMetrics EWMA volatility (section 6.8 step 2)."""

from __future__ import annotations

import numpy as np

LAMBDA = 0.94
SEED_N = 30


def ewma_variance(eps: np.ndarray, lam: float = LAMBDA, seed_n: int = SEED_N) -> np.ndarray:
    """sigma2[0] = sample variance of the first ``seed_n`` values; sigma2[t] = lam*sigma2[t-1] + (1-lam)*eps[t-1]**2.

    Returns an array of length len(eps) + 1: sigma2[t] is the variance for observation t, and the last element is the
    one-step-ahead forecast (for the day after the series ends).
    """
    eps = np.asarray(eps, dtype=float)
    if len(eps) < seed_n:
        raise ValueError(f"need at least {seed_n} observations")
    s2 = np.empty(len(eps) + 1)
    s2[0] = np.var(eps[:seed_n], ddof=1)
    for t in range(1, len(eps) + 1):
        s2[t] = lam * s2[t - 1] + (1 - lam) * eps[t - 1] ** 2
    return s2


def ewma_forecast_sigma(eps: np.ndarray, lam: float = LAMBDA, seed_n: int = SEED_N) -> float:
    return float(np.sqrt(ewma_variance(eps, lam, seed_n)[-1]))
