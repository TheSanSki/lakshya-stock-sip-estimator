"""Load the built planner table (read-only; used by the web app)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd


class PlannerDataMissing(FileNotFoundError):
    pass


@dataclass(frozen=True)
class PlannerData:
    table: np.ndarray
    months: list[str]
    meta: dict

    @property
    def block_length(self) -> float:
        return float(self.meta["block_length"])


@lru_cache(maxsize=4)
def load_planner_data(planner_dir: str) -> PlannerData:
    d = Path(planner_dir)
    csv, meta = d / "monthly_returns.csv", d / "meta.json"
    if not csv.exists() or not meta.exists():
        raise PlannerDataMissing("Planner data has not been built yet. See README: 'Building the planner data'.")
    df = pd.read_csv(csv, dtype={"month": str})
    table = df[["r_equity", "r_debt", "infl"]].to_numpy(dtype=float)
    return PlannerData(table=table, months=df["month"].tolist(), meta=json.loads(meta.read_text()))


def load_calibration(planner_dir: str) -> dict:
    path = Path(planner_dir) / "calibration.json"
    if not path.exists():
        raise PlannerDataMissing("Calibration has not been computed yet (needs the planner data).")
    return json.loads(path.read_text())
