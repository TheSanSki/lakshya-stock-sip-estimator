"""Download the CPI (All-India, Combined, General) base-2012 series from MoSPI's official API into data/raw/cpi/.

    python -m lakshya.jobs.fetch_cpi

Writes cpi_2012_back.csv (2011-2012 back series), cpi_2012_current.csv (2013 onwards) and series.toml, and records
each in data/raw/manifest.json. The base-2024 series (2026 onwards) and CPI-IW (before 2011) are not served by this
API at the time of writing; add them by hand as described in docs/DATA.md.
"""

from __future__ import annotations

import logging
import sys
from datetime import date

import pandas as pd

from lakshya.config import get_settings
from lakshya.ingest.cpi import MOSPI_CPI_API, fetch_mospi_year
from lakshya.ingest.http import CachedClient
from lakshya.store import atomic_write_text, update_manifest

log = logging.getLogger("fetch_cpi")


def _csv(s: pd.Series) -> str:
    return "month,index\n" + "".join(f"{m},{v}\n" for m, v in s.items())


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    s = get_settings("public")
    out = s.raw_dir / "cpi"
    out.mkdir(parents=True, exist_ok=True)
    today = date.today()
    with CachedClient() as client:
        back = pd.concat([fetch_mospi_year(client, 2012, "Back", y) for y in (2011, 2012)]).sort_index()
        current = pd.concat(
            [fetch_mospi_year(client, 2012, "Current", y) for y in range(2012, today.year + 1)]
        ).sort_index()
    back = back[~back.index.duplicated()]
    current = current[~current.index.duplicated()]
    if back.empty or current.empty:
        log.error("MoSPI returned no data")
        return 1
    files = {
        "cpi_2012_back.csv": ("CPI Combined General, base 2012=100, back series (MoSPI)", back, "Back"),
        "cpi_2012_current.csv": ("CPI Combined General, base 2012=100 (MoSPI)", current, "Current"),
    }
    toml = []
    for fname, (name, series, kind) in files.items():
        atomic_write_text(out / fname, _csv(series))
        update_manifest(
            s.raw_dir / "manifest.json",
            {
                "name": name,
                "source_url": f"{MOSPI_CPI_API}?base_year=2012&series={kind}&state_code=99&sector_code=3&group_code=0",
                "retrieved": today.isoformat(),
                "terms": "Government of India open data (MoSPI eSankhyiki API); credit MoSPI",
                "path": f"data/raw/cpi/{fname}",
                "months": f"{series.index.min()} to {series.index.max()}",
            },
        )
        entry = f'[[series]]\nname = "{name}"\nfile = "{fname}"\n'
        if kind == "Current":
            # Same base (2012=100) as the back series, so the official linking factor is 1.
            entry += "linking_factor = 1.0\n"
        toml.append(entry)
        log.info("%s: %d months, %s to %s", fname, len(series), series.index.min(), series.index.max())
    atomic_write_text(out / "series.toml", "\n".join(toml))
    return 0


if __name__ == "__main__":
    sys.exit(main())
