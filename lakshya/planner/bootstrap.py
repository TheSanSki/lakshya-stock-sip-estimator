"""Stationary bootstrap (Politis & Romano 1994) over rows of the planner table (section 6.3)."""

from __future__ import annotations

import numpy as np

B_MIN, B_MAX = 3, 24


def choose_block_length(table: np.ndarray) -> int:
    """Max over columns of the Politis-White (2004, PPW 2009 correction) stationary estimate; rounded; clamped.

    Needs the ``arch`` package (jobs only). The web app reads the stored value from meta.json.
    """
    import pandas as pd
    from arch.bootstrap import optimal_block_length

    est = optimal_block_length(pd.DataFrame(table))
    b = float(est["stationary"].max())
    return int(min(B_MAX, max(B_MIN, round(b))))


def stationary_indices(n_rows: int, n_paths: int, horizon: int, b: float, rng: np.random.Generator) -> np.ndarray:
    """(n_paths, horizon) row indices. Start uniform; each step jump to a new uniform row with prob 1/b,
    otherwise take the next row, wrapping circularly."""
    if n_rows < 1 or horizon < 1:
        raise ValueError("need at least one row and one step")
    p = 1.0 / b
    idx = np.empty((n_paths, horizon), dtype=np.int32)
    jumps = rng.random((n_paths, horizon)) < p
    fresh = rng.integers(0, n_rows, size=(n_paths, horizon), dtype=np.int32)
    idx[:, 0] = fresh[:, 0]
    for t in range(1, horizon):
        idx[:, t] = np.where(jumps[:, t], fresh[:, t], (idx[:, t - 1] + 1) % n_rows)
    return idx
