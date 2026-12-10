"""Build the planner table, meta.json and calibration.json from real downloaded data (sections 5.1, 5.2, 6.2, 6.7).

python -m lakshya.jobs.build_planner_data --pick
    Search mfapi.in for candidate data funds and print their NAV history ranges. Nothing is written.

python -m lakshya.jobs.build_planner_data --equity CODE --debt CODE
    Fetch both funds, read the CPI files in data/raw/cpi/, build data/planner/*.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date
from pathlib import Path

import pandas as pd

from lakshya.config import get_settings
from lakshya.ingest import cpi as cpi_mod
from lakshya.ingest import mf
from lakshya.ingest.http import CachedClient
from lakshya.planner.bootstrap import choose_block_length
from lakshya.planner.calibrate import calibration
from lakshya.planner.returns import flag_outliers, month_end_nav, monthly_returns
from lakshya.store import atomic_write_text, update_manifest

log = logging.getLogger("build_planner_data")

EQUITY_QUERIES = ["nifty 50 index fund", "nifty index fund", "index fund nifty"]
HOUSES = [
    "hdfc",
    "icici prudential",
    "aditya birla sun life",
    "sbi",
    "kotak",
    "nippon india",
    "uti",
    "franklin india",
    "axis",
    "dsp",
    "tata",
    "bandhan",
    "lic mf",
    "hsbc",
    "invesco india",
]
# mfapi search returns at most ~15 hits per query, so search fund house by fund house.
DEBT_QUERIES = [f"{h} {kind}" for h in HOUSES for kind in ("short term", "short duration", "liquid")]


def pick(client: CachedClient, limit: int = 12) -> None:
    for label, queries, must in (
        ("Nifty 50 index fund (equity data source)", EQUITY_QUERIES, ("nifty", "index")),
        ("Short-duration / liquid debt fund (debt data source)", DEBT_QUERIES, ()),
    ):
        seen: dict[str, str] = {}
        for q in queries:
            for hit in mf.search(q, client):
                name = hit.get("schemeName", "")
                low = name.lower()
                if "growth" not in low or "idcw" in low or "dividend" in low:
                    continue
                if must and not all(m in low for m in must):
                    continue
                if "next 50" in low or "junior" in low:
                    continue
                seen[str(hit["schemeCode"])] = name
        rows = []
        for code, name in seen.items():
            try:
                _, navs = mf.fetch_scheme(code, client)
            except Exception as exc:  # noqa: BLE001
                log.warning("skip %s: %s", code, exc)
                continue
            if (date.today() - navs["date"].max()).days > 30:
                continue  # closed or merged scheme
            rows.append((navs["date"].min(), navs["date"].max(), code, name, len(navs)))
        rows.sort()
        print(f"\n== {label}: oldest history first ==")
        for first, last, code, name, n in rows[:limit]:
            print(f"  {code:>8}  {first} .. {last}  ({n} NAVs)  {name}")
    print("\nConfirm the codes, then run with --equity CODE --debt CODE.")


def build_table(eq_navs: pd.DataFrame, debt_navs: pd.DataFrame, cpi: pd.DataFrame, as_of: date) -> pd.DataFrame:
    r_e = monthly_returns(month_end_nav(eq_navs, as_of))
    r_d = monthly_returns(month_end_nav(debt_navs, as_of))
    cpi_s = pd.Series(cpi["index"].values, index=pd.PeriodIndex(cpi["month"], freq="M")).sort_index()
    infl = (cpi_s / cpi_s.shift(1) - 1).dropna()
    df = pd.concat({"r_equity": r_e, "r_debt": r_d, "infl": infl}, axis=1, join="inner").dropna().sort_index()
    df.index = df.index.astype(str)
    df.index.name = "month"
    return df.reset_index()


def build(equity_code: str, debt_code: str, client: CachedClient, out_dir: Path, raw_dir: Path) -> dict:
    as_of = date.today()
    eq_meta, eq_navs = mf.fetch_scheme(equity_code, client)
    debt_meta, debt_navs = mf.fetch_scheme(debt_code, client)
    cpi_df, links = cpi_mod.load_chain(raw_dir / "cpi")

    table = build_table(eq_navs, debt_navs, cpi_df, as_of)
    if len(table) < 36:
        raise SystemExit(f"only {len(table)} common months; check the inputs")
    review = {
        "equity": flag_outliers(table.set_index("month")["r_equity"]),
        "debt": flag_outliers(table.set_index("month")["r_debt"]),
    }
    b = choose_block_length(table[["r_equity", "r_debt", "infl"]].to_numpy())

    out_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out_dir / "monthly_returns.csv", table.to_csv(index=False, float_format="%.8f"))
    cpi_df.to_csv(out_dir / "cpi_monthly.csv", index=False, float_format="%.4f")
    sources = sorted(set(cpi_df.loc[cpi_df["month"].isin(table["month"]), "source_series"]))
    meta = {
        "funds": {
            "equity": {
                "scheme_code": equity_code,
                "name": eq_meta.get("scheme_name"),
                "fund_house": eq_meta.get("fund_house"),
                "role": "data source (not a recommendation)",
            },
            "debt": {
                "scheme_code": debt_code,
                "name": debt_meta.get("scheme_name"),
                "fund_house": debt_meta.get("fund_house"),
                "role": "data source (not a recommendation)",
            },
        },
        "cpi_series": sources,
        "cpi_links": links,
        "first_month": table["month"].iloc[0],
        "last_month": table["month"].iloc[-1],
        "rows": len(table),
        "block_length": b,
        "outliers_for_review": review,
        "build_date": as_of.isoformat(),
    }
    atomic_write_text(out_dir / "meta.json", json.dumps(meta, indent=2))

    cal = calibration(table[["r_equity", "r_debt", "infl"]].to_numpy(), table["month"].tolist(), b)
    atomic_write_text(out_dir / "calibration.json", json.dumps(cal, indent=1))

    for code, m in ((equity_code, eq_meta), (debt_code, debt_meta)):
        update_manifest(
            raw_dir / "manifest.json",
            {
                "name": f"NAV history: {m.get('scheme_name')}",
                "source_url": f"{mf.MFAPI}/{code}",
                "retrieved": as_of.isoformat(),
                "terms": "mfapi.in: free public API serving AMFI NAV data",
                "path": None,
            },
        )
    return meta


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pick", action="store_true")
    ap.add_argument("--equity")
    ap.add_argument("--debt")
    args = ap.parse_args(argv)
    s = get_settings("public")
    with CachedClient() as client:
        if args.pick:
            pick(client)
            return 0
        if not (args.equity and args.debt):
            ap.error("give --pick, or both --equity and --debt")
        meta = build(args.equity, args.debt, client, s.planner_dir, s.raw_dir)
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
