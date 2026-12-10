"""Digest API (sections 6.8, 6.9): serves the digest the daily job wrote. Read-only."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from lakshya import store
from lakshya.config import get_settings

router = APIRouter(prefix="/api")


@router.get("/digest")
def digest() -> dict:
    s = get_settings()
    d = store.read_json(s.store_dir / "digest" / "latest.json")
    if d is None:
        raise HTTPException(status_code=503, detail="No digest yet: the daily job has not run.")
    status = store.read_status(s.store_dir)["sources"]
    d["prices_last_updated"] = (status.get("prices") or {}).get("last_success")
    return d
