"""Market model (MacKinlay 1997): OLS of stock return on market return (section 6.8 step 1)."""

from __future__ import annotations

import numpy as np


def fit(r_stock: np.ndarray, r_market: np.ndarray) -> tuple[float, float]:
    """Return (alpha, beta) from OLS of r_stock on r_market."""
    x = np.asarray(r_market, dtype=float)
    y = np.asarray(r_stock, dtype=float)
    if len(x) != len(y) or len(x) < 3:
        raise ValueError("need matching series with at least 3 observations")
    xm, ym = x.mean(), y.mean()
    var = ((x - xm) ** 2).sum()
    beta = 0.0 if var == 0 else float(((x - xm) * (y - ym)).sum() / var)
    return float(ym - beta * xm), beta


def abnormal(r_stock, r_market, alpha: float, beta: float):
    return np.asarray(r_stock, dtype=float) - (alpha + beta * np.asarray(r_market, dtype=float))
