"""Shared fixtures. Everything here is SYNTHETIC test data, never shown in the app."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from lakshya.planner.calibrate import calibration


@pytest.fixture
def synthetic_planner_dir(tmp_path, monkeypatch):
    rng = np.random.default_rng(123)
    n = 180
    months = [str(m) for m in pd.period_range("2005-01", periods=n, freq="M")]
    df = pd.DataFrame(
        {
            "month": months,
            "r_equity": rng.normal(0.01, 0.05, n),
            "r_debt": rng.normal(0.006, 0.003, n),
            "infl": rng.normal(0.005, 0.004, n),
        }
    )
    d = tmp_path / "planner"
    d.mkdir()
    df.to_csv(d / "monthly_returns.csv", index=False)
    meta = {
        "funds": {"equity": {"name": "SYNTHETIC EQUITY"}, "debt": {"name": "SYNTHETIC DEBT"}},
        "cpi_series": ["SYNTHETIC CPI"],
        "first_month": months[0],
        "last_month": months[-1],
        "rows": n,
        "block_length": 6,
        "build_date": "2026-01-01",
    }
    (d / "meta.json").write_text(json.dumps(meta))
    cal = calibration(df[["r_equity", "r_debt", "infl"]].to_numpy(), months, 6, n_paths=500)
    (d / "calibration.json").write_text(json.dumps(cal))
    monkeypatch.setenv("LAKSHYA_PLANNER_DIR", str(d))
    return d


@pytest.fixture
def empty_store(tmp_path, monkeypatch):
    d = tmp_path / "store"
    d.mkdir()
    monkeypatch.setenv("LAKSHYA_STORE_DIR", str(d))
    return d
