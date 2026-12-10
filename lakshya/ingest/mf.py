"""Mutual fund NAVs from mfapi.in (AMFI data), with AMFI's daily NAV file as fallback."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import quote

import pandas as pd

from lakshya.ingest.http import CachedClient

MFAPI = "https://api.mfapi.in/mf"
AMFI_NAV_ALL = "https://portal.amfiindia.com/spages/NAVAll.txt"


class ShapeError(ValueError):
    """mfapi.in returned something other than the documented shape."""


def parse_scheme(payload: dict) -> tuple[dict, pd.DataFrame]:
    """Validate an mfapi ``/mf/{code}`` payload and return (meta, DataFrame[date, nav]) sorted oldest first."""
    if not isinstance(payload, dict) or "meta" not in payload or "data" not in payload:
        raise ShapeError("mfapi response lacks 'meta'/'data' keys")
    rows = payload["data"]
    if not isinstance(rows, list) or not rows:
        raise ShapeError("mfapi 'data' is empty or not a list")
    sample = rows[0]
    if not isinstance(sample, dict) or not {"date", "nav"} <= set(sample):
        raise ShapeError(f"mfapi rows should have 'date' and 'nav'; got {sorted(sample)}")
    records = []
    for r in rows:
        try:
            d = datetime.strptime(r["date"], "%d-%m-%Y").date()
            nav = float(r["nav"])
        except (ValueError, TypeError) as exc:
            raise ShapeError(f"bad mfapi row {r!r}") from exc
        if nav > 0:
            records.append((d, nav))
    df = pd.DataFrame(records, columns=["date", "nav"]).drop_duplicates("date").sort_values("date")
    return payload["meta"], df.reset_index(drop=True)


def fetch_scheme(code: str, client: CachedClient) -> tuple[dict, pd.DataFrame]:
    return parse_scheme(client.get_json(f"{MFAPI}/{code}"))


def search(query: str, client: CachedClient) -> list[dict]:
    res = client.get_json(f"{MFAPI}/search?q={quote(query)}")
    if not isinstance(res, list):
        raise ShapeError("mfapi search should return a list")
    return res


def parse_amfi_navall(text: str, codes: set[str]) -> dict[str, tuple[str, float]]:
    """Parse AMFI's NAVAll.txt (semicolon separated). Returns {code: (date_str, nav)} for the requested codes."""
    out: dict[str, tuple[str, float]] = {}
    for line in text.splitlines():
        parts = line.split(";")
        if len(parts) < 6 or parts[0] not in codes:
            continue
        try:
            out[parts[0]] = (parts[5].strip(), float(parts[4]))
        except ValueError:
            continue
    return out
