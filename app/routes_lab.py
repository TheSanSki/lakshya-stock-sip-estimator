"""Lab API (section 6.11): serves the event-study summary the daily job wrote. Read-only."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from lakshya import store
from lakshya.config import get_settings

router = APIRouter(prefix="/api")


@router.get("/lab")
def lab() -> dict:
    d = store.read_json(get_settings().store_dir / "lab" / "summary.json")
    if d is None:
        raise HTTPException(
            status_code=503, detail="The lab has no results yet: the daily job has not run the event study."
        )
    return d
