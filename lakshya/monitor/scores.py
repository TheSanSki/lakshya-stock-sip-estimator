"""Scores for the monitor: z-scores and p-values, the modified z-score for volume, fund NAV z-scores."""

from __future__ import annotations

import math

import numpy as np

from lakshya.monitor.ewma import ewma_forecast_sigma
from lakshya.monitor.market_model import abnormal, fit

MIN_HISTORY = 120
MAX_HISTORY = 250
MIN_ABS_AR = 0.015
VOLUME_WINDOW = 60
VOLUME_FLAG = 3.5
FUND_FLAG = 3.0


def two_sided_p(z: float) -> float:
    """Two-sided p-value from the standard normal: P(|Z| >= |z|) = erfc(|z| / sqrt 2)."""
    return math.erfc(abs(z) / math.sqrt(2))


def modified_z(v_today: float, history) -> float | None:
    """Iglewicz-Hoaglin modified z-score: 0.6745 * (v - median) / MAD. None when MAD is 0."""
    h = np.asarray(history, dtype=float)
    h = h[~np.isnan(h)]
    if len(h) == 0:
        return None
    med = float(np.median(h))
    mad = float(np.median(np.abs(h - med)))
    if mad == 0:
        return None
    return 0.6745 * (float(v_today) - med) / mad


def score_stock(r: np.ndarray, r_m: np.ndarray) -> dict | None:
    """Score the LAST observation of aligned daily return arrays against the window before it.

    Estimation window: the up-to-250 days ending the day before. Needs >= 120 days of history.
    """
    r = np.asarray(r, dtype=float)
    r_m = np.asarray(r_m, dtype=float)
    hist_r, hist_m = r[:-1][-MAX_HISTORY:], r_m[:-1][-MAX_HISTORY:]
    if len(hist_r) < MIN_HISTORY:
        return None
    alpha, beta = fit(hist_r, hist_m)
    resid = abnormal(hist_r, hist_m, alpha, beta)
    sigma = ewma_forecast_sigma(resid)
    ar = float(abnormal(r[-1:], r_m[-1:], alpha, beta)[0])
    z = ar / sigma if sigma > 0 else 0.0
    return {
        "r": float(r[-1]),
        "r_market": float(r_m[-1]),
        "alpha": alpha,
        "beta": beta,
        "AR": ar,
        "sigma": sigma,
        "z": z,
        "p": two_sided_p(z),
    }


def score_fund(nav_returns: np.ndarray) -> dict | None:
    """Daily NAV change z-score against the fund's own EWMA volatility (no market model)."""
    x = np.asarray(nav_returns, dtype=float)
    hist = x[:-1][-MAX_HISTORY:]
    if len(hist) < MIN_HISTORY:
        return None
    sigma = ewma_forecast_sigma(hist)
    z = float(x[-1]) / sigma if sigma > 0 else 0.0
    return {"r": float(x[-1]), "sigma": sigma, "z": z, "flag": abs(z) >= FUND_FLAG}
