"""Planner API: /api/plan, /api/plan/solve, /api/calibration (sections 6.4-6.7)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from lakshya.config import PROJECTION_LABEL, get_settings
from lakshya.planner.data import PlannerDataMissing, load_calibration, load_planner_data
from lakshya.planner.simulate import Plan, run_plan
from lakshya.planner.solver import required_sip
from lakshya.planner.tax import RULES_TEXT

router = APIRouter(prefix="/api")


class PlanRequest(BaseModel):
    goal_today: float = Field(ge=10_000, le=1_000_000_000, description="Goal in today's rupees")
    years: int = Field(ge=1, le=30)
    sip_month1: float = Field(ge=0, le=1_000_000)
    step_up: float = Field(default=0.0, ge=0, le=0.25, description="Annual step-up as a fraction")
    w_equity: float = Field(default=0.7, ge=0, le=1)
    current_corpus: float = Field(default=0, ge=0, le=10_000_000_000)
    slab_rate: float = Field(default=0.30, ge=0, le=0.5)
    cautious: bool = False
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    n_paths: int = Field(default=10_000, ge=100, le=10_000)

    def to_plan(self) -> Plan:
        return Plan(**self.model_dump())


class SolveRequest(PlanRequest):
    sip_month1: float = Field(default=0, ge=0, le=1_000_000)
    target_prob: float = Field(default=0.8, ge=0.5, le=0.99)


def _data():
    try:
        return load_planner_data(str(get_settings().planner_dir))
    except PlannerDataMissing as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _data_info(d) -> dict:
    m = d.meta
    return {
        "first_month": m.get("first_month"),
        "last_month": m.get("last_month"),
        "rows": m.get("rows"),
        "block_length": m.get("block_length"),
        "funds": m.get("funds"),
        "cpi_series": m.get("cpi_series"),
        "build_date": m.get("build_date"),
    }


@router.post("/plan")
def plan(req: PlanRequest) -> dict:
    d = _data()
    out = run_plan(d.table, req.to_plan(), d.block_length, d.months)
    out.update(label=PROJECTION_LABEL, tax_rules=RULES_TEXT, data=_data_info(d), inputs=req.model_dump())
    return out


@router.post("/plan/solve")
def solve(req: SolveRequest) -> dict:
    d = _data()
    plan_ = Plan(**req.model_dump(exclude={"target_prob"}))
    out = required_sip(d.table, plan_, d.block_length, req.target_prob)
    out.update(target_prob=req.target_prob, label=PROJECTION_LABEL)
    return out


@router.get("/calibration")
def calibration() -> dict:
    try:
        cal = load_calibration(str(get_settings().planner_dir))
    except PlannerDataMissing as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    cal["label"] = PROJECTION_LABEL
    return cal


@router.get("/plan/meta")
def plan_meta() -> dict:
    return _data_info(_data())
