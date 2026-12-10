"""Benjamini-Hochberg (1995) false discovery rate control (section 6.8 step 4)."""

from __future__ import annotations

import numpy as np


def benjamini_hochberg(pvalues, q: float = 0.10) -> np.ndarray:
    """Boolean mask of rejected hypotheses: reject the k smallest p-values, where k is the largest i with
    p_(i) <= i/m * q."""
    p = np.asarray(pvalues, dtype=float)
    m = len(p)
    if m == 0:
        return np.zeros(0, dtype=bool)
    order = np.argsort(p)
    thresh = q * np.arange(1, m + 1) / m
    below = p[order] <= thresh
    reject = np.zeros(m, dtype=bool)
    if below.any():
        k = int(np.max(np.nonzero(below)[0]))
        reject[order[: k + 1]] = True
    return reject
