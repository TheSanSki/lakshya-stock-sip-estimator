"""CPI inflation from manually downloaded MoSPI / Labour Bureau files.

The owner saves each series as a CSV under ``data/raw/cpi/`` with columns ``month,index`` (``month`` = ``YYYY-MM``)
and lists them, oldest first, in ``data/raw/cpi/series.toml``::

    [[series]]
    name = "CPI-IW (Labour Bureau, All-India), proxy"
    file = "cpi_iw.csv"

    [[series]]
    name = "CPI Combined General, base 2012"
    file = "cpi_2012.csv"

    [[series]]
    name = "CPI Combined General, base 2024"
    file = "cpi_2024.csv"
    # optional, only when series do not overlap and MoSPI publishes an official factor:
    # linking_factor = 1.234

Series are chain-linked newest-backwards (section 5.2).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


class ChainLinkError(ValueError):
    pass


@dataclass
class Series:
    name: str
    values: pd.Series  # PeriodIndex('M') -> float
    linking_factor: float | None = None


def read_series_csv(path: Path) -> pd.Series:
    df = pd.read_csv(path, dtype={"month": str})
    if set(df.columns) < {"month", "index"}:
        raise ValueError(f"{path} must have columns month,index")
    s = pd.Series(df["index"].astype(float).values, index=pd.PeriodIndex(df["month"], freq="M"))
    s = s[~s.index.duplicated(keep="last")].sort_index()
    if (s <= 0).any():
        raise ValueError(f"{path} has non-positive index values")
    return s


def chain_link(old: pd.Series, new: pd.Series, linking_factor: float | None = None) -> tuple[pd.Series, float]:
    """Scale ``old`` onto ``new``'s base and splice: ``old`` is used only before ``new`` starts.

    With an overlap, factor = mean(new_overlap) / mean(old_overlap). Without one, the official ``linking_factor``
    is required and the series must be adjacent (old ends the month before new starts).
    """
    overlap = old.index.intersection(new.index)
    if len(overlap):
        factor = float(new.loc[overlap].mean() / old.loc[overlap].mean())
    else:
        if linking_factor is None:
            raise ChainLinkError(
                "series do not overlap and no official linking factor was given; stop and report (section 5.2)"
            )
        if old.index.max() + 1 != new.index.min():
            raise ChainLinkError("series neither overlap nor are adjacent")
        factor = float(linking_factor)
    before = old[old.index < new.index.min()] * factor
    return pd.concat([before, new]).sort_index(), factor


def splice_jump_ok(index: pd.Series, splice: pd.Period, quantile: float = 0.99) -> bool:
    """True when |monthly inflation| at the splice month is no larger than the series' 99th percentile."""
    infl = index.pct_change().dropna()
    if splice not in infl.index:
        return True
    limit = float(np.quantile(np.abs(infl.values), quantile))
    return abs(float(infl.loc[splice])) <= limit + 1e-12


def load_chain(raw_cpi_dir: Path) -> tuple[pd.DataFrame, list[dict]]:
    """Read ``series.toml`` and chain-link all series. Returns (DataFrame[month, index, source_series], links)."""
    manifest = raw_cpi_dir / "series.toml"
    if not manifest.exists():
        raise FileNotFoundError(
            f"{manifest} not found. Download CPI files manually (see docs/DATA.md) and list them there."
        )
    with manifest.open("rb") as fh:
        spec = tomllib.load(fh)
    series = [
        Series(s["name"], read_series_csv(raw_cpi_dir / s["file"]), s.get("linking_factor"))
        for s in spec.get("series", [])
    ]
    if not series:
        raise ValueError("series.toml lists no series")
    combined = series[0].values
    labels = pd.Series(series[0].name, index=combined.index)
    links: list[dict] = []
    for nxt in series[1:]:
        combined, factor = chain_link(combined, nxt.values, nxt.linking_factor)
        start = nxt.values.index.min()
        labels = pd.concat([labels[labels.index < start], pd.Series(nxt.name, index=nxt.values.index)])
        splice = start
        ok = splice_jump_ok(combined, splice)
        links.append({"into": nxt.name, "factor": factor, "splice": str(splice), "jump_ok": ok})
        if not ok:
            raise ChainLinkError(f"inflation jump at splice {splice} exceeds the 99th percentile; check the files")
    labels = labels.sort_index()
    df = pd.DataFrame(
        {
            "month": combined.index.astype(str),
            "index": combined.values,
            "source_series": labels.loc[combined.index].values,
        }
    )
    return df, links


# ---------- optional: fetch from MoSPI's official eSankhyiki API ----------

MOSPI_CPI_API = "https://api.mospi.gov.in/api/cpi/getCPIIndex"
MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ],
        start=1,
    )
}


def parse_mospi_rows(rows: list[dict]) -> pd.Series:
    """All-India / Combined / General-Overall rows -> monthly Series. Other subgroups are ignored."""
    out = {}
    for r in rows:
        if r.get("state") != "All India" or r.get("sector") != "Combined" or r.get("subgroup") != "General-Overall":
            continue
        if r.get("index") in (None, "", "NA"):
            continue
        out[pd.Period(year=int(r["year"]), month=MONTHS[r["month"]], freq="M")] = float(r["index"])
    return pd.Series(out, dtype=float).sort_index()


def fetch_mospi_year(client, base_year: int, series: str, year: int) -> pd.Series:
    url = (
        f"{MOSPI_CPI_API}?base_year={base_year}&series={series}&year={year}"
        "&state_code=99&sector_code=3&group_code=0&format=JSON&limit=100"
    )
    payload = client.get_json(url)
    if not isinstance(payload, dict) or "data" not in payload:
        raise ValueError(f"unexpected MoSPI response shape for {url}")
    return parse_mospi_rows(payload["data"])
