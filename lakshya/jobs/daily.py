"""The daily job (section 8).

Order: prices -> funds -> announcements -> news (match, dedupe, score) -> alerts -> explanations -> lab -> digest -> status.
Each step logs counts and timing; a failing step marks its source stale but the job continues; the exit code is
non-zero if any step failed.

    python -m lakshya.jobs.daily                 # public mode (sample watchlist, data/store)
    python -m lakshya.jobs.daily --local         # local mode (~/.lakshya), Google News RSS enabled
    python -m lakshya.jobs.daily --fixtures DIR  # offline run on recorded fixtures (tests)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path

from lakshya import store
from lakshya.config import Settings, Watchlist, get_settings, load_watchlist
from lakshya.ingest import announcements as ann_mod
from lakshya.ingest import mf
from lakshya.ingest.intraday import IST
from lakshya.ingest.prices import CSVProvider, PriceProvider, YFinanceProvider
from lakshya.monitor import digest as dg

log = logging.getLogger("daily")

FIRST_RUN_DAYS = 600  # calendar days, about 400 trading days
OVERLAP_DAYS = 10
RECENT_ANNOUNCEMENT_DAYS = 3

Fetch = Callable[[str], bytes]


@dataclass
class Context:
    settings: Settings
    watchlist: Watchlist
    provider: PriceProvider
    fetch: Fetch
    today: date
    feeds: dict
    failed: list[str] = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    # in-memory results passed between steps
    tested: list[dict] = field(default_factory=list)
    alerts: list[dict] = field(default_factory=list)
    fund_records: list[dict] = field(default_factory=list)
    day: str | None = None
    # date of a trading session that hasn't finished yet (a manual daytime run); its bars are not stored
    open_session: str | None = None


# Yahoo's daily bar for today is still moving until the close; treat a session as final from 16:00 IST.
SESSION_FINAL = dtime(16, 0)


def open_session_date(now: datetime) -> str | None:
    """The IST date of today's session if it may still be trading, else None. Holidays aren't known; that is harmless
    here (no bars are dated on a holiday)."""
    t = now.astimezone(IST)
    return t.date().isoformat() if t.weekday() < 5 and t.time() < SESSION_FINAL else None


def load_feeds(settings: Settings) -> dict:
    with (settings.config_dir / "news_feeds.toml").open("rb") as fh:
        return tomllib.load(fh)


def step(name: str, source: str | None = None):
    """Run a step: log timing and counts, record status, never let one failure stop the job."""

    def deco(fn):
        def run(ctx: Context) -> None:
            t0 = time.monotonic()
            try:
                detail = fn(ctx) or ""
                if source:
                    store.update_status(ctx.settings.store_dir, source, True, detail)
                log.info("%-14s ok   %5.1fs %s", name, time.monotonic() - t0, detail)
            except Exception as exc:  # noqa: BLE001 - a failing step marks its source stale and the job continues
                ctx.failed.append(name)
                if source:
                    store.update_status(ctx.settings.store_dir, source, False, f"{type(exc).__name__}: {exc}"[:300])
                log.error("%-14s FAIL %5.1fs %s: %s", name, time.monotonic() - t0, type(exc).__name__, exc)

        run.step_name = name
        return run

    return deco


@step("prices", "prices")
def step_prices(ctx: Context) -> str:
    existing = store.read_prices(ctx.settings.store_dir)
    symbols = list(dict.fromkeys(ctx.watchlist.stocks + [ctx.watchlist.benchmark] + ctx.watchlist.indices))
    have = set(existing["symbol"]) if not existing.empty else set()
    if existing.empty or not set(symbols) <= have:
        start = ctx.today - timedelta(days=FIRST_RUN_DAYS)
    else:
        start = date.fromisoformat(existing["date"].max()) - timedelta(days=OVERLAP_DAYS)
    bars = ctx.provider.daily_bars(symbols, start, ctx.today)
    skipped = ""
    if ctx.open_session and not bars.empty:
        unfinished = bars["date"] == ctx.open_session
        if unfinished.any():
            bars = bars[~unfinished]
            skipped = f"; skipped {int(unfinished.sum())} bars of the unfinished {ctx.open_session} session"
    if bars.empty:
        raise RuntimeError("no price bars returned")
    added = store.append_prices(ctx.settings.store_dir, bars)
    ctx.counts["prices"] = added
    return f"{len(bars)} bars fetched, {added} new, latest {bars['date'].max()}{skipped}"


@step("funds", "funds")
def step_funds(ctx: Context) -> str:
    navs = {}
    for f in ctx.watchlist.funds:
        meta, df = mf.parse_scheme(json.loads(ctx.fetch(f"{mf.MFAPI}/{f.scheme_code}")))
        navs[f.scheme_code] = (meta.get("scheme_name") or f.name, df.tail(400))
    ctx.fund_records = dg.fund_scores(navs)
    store.write_json(ctx.settings.store_dir / "funds" / "latest.json", ctx.fund_records)
    return f"{len(ctx.fund_records)} funds"


@step("announcements", "announcements")
def step_announcements(ctx: Context) -> str:
    records, errors = [], []
    for f in ctx.feeds.get("nse", []):
        try:
            records.extend(ann_mod.parse_feed(ctx.fetch(f["url"]), f["feed"]))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{f['feed']}: {exc}")
    if errors and not records:
        raise RuntimeError("; ".join(errors)[:300])
    records = _attach_announcement_symbols(ctx, records)
    added = store.append_partitioned(ctx.settings.store_dir / "announcements", records, ts_field="published_at")
    ctx.counts["announcements"] = added
    return f"{len(records)} items, {added} new" + (f"; partial failures: {len(errors)}" if errors else "")


def _attach_announcement_symbols(ctx: Context, records: list[dict]) -> list[dict]:
    """Fill symbol from the company name when the link did not carry one (phase 3 entity matcher, if present)."""
    try:
        from lakshya.news.entities import EntityMatcher
    except ImportError:
        return records
    matcher = EntityMatcher.from_csv(ctx.settings.config_dir / "aliases.csv")
    for r in records:
        if not r.get("symbol"):
            found = matcher.match(r.get("company") or r["title"])
            r["symbol"] = found[0] if len(found) == 1 else None
    return records


@step("news", "news")
def step_news(ctx: Context) -> str:
    from lakshya.news.pipeline import run_news

    return run_news(ctx)


def _recent(folder: Path, today: date, days: int) -> list[dict]:
    months = {(today - timedelta(days=d)).strftime("%Y-%m") for d in range(days + 1)}
    return store.read_partitioned(folder, months)


@step("alerts", "alerts")
def step_alerts(ctx: Context) -> str:
    prices = store.read_prices(ctx.settings.store_dir)
    if prices.empty:
        raise RuntimeError("no stored prices")
    ctx.tested = dg.detect_stocks(prices, ctx.watchlist.stocks, ctx.watchlist.benchmark)
    ctx.day = ctx.tested[0]["date"] if ctx.tested else str(prices["date"].max())
    ctx.alerts = dg.alert_records(ctx.tested)
    return f"{len(ctx.tested)} stocks tested on {ctx.day}, {sum(a['move_alert'] for a in ctx.alerts)} moves, " + (
        f"{sum(a['volume_flag'] for a in ctx.alerts)} volume flags"
    )


@step("explanations")
def step_explanations(ctx: Context) -> str:
    if not ctx.day:
        return "no trading day"
    anns = _recent(ctx.settings.store_dir / "announcements", ctx.today, 3)
    news = _recent(ctx.settings.store_dir / "news", ctx.today, 3)
    n = 0
    for a in ctx.alerts:
        a["explanations"] = dg.explanations(a["symbol"], a["date"], anns, news)
        n += len(a["explanations"])
    store.append_partitioned(ctx.settings.store_dir / "alerts", ctx.alerts, ts_field="date")
    return f"{n} explanations attached"


@step("lab", "lab")
def step_lab(ctx: Context) -> str:
    from lakshya.lab.event_study import update_lab

    return update_lab(ctx.settings.store_dir, ctx.watchlist)


@step("goals")
def step_goals(ctx: Context) -> str:
    if not ctx.settings.is_local:
        return "public mode: skipped"
    from lakshya.lab.goal_link import update_goal_link

    return update_goal_link(ctx.settings)


@step("digest", "digest")
def step_digest(ctx: Context) -> str:
    status = store.read_status(ctx.settings.store_dir)["sources"]
    stale = {k: not v.get("ok", False) for k, v in status.items() if k in {"prices", "announcements", "news", "funds"}}
    anns = _recent(ctx.settings.store_dir / "announcements", ctx.today, RECENT_ANNOUNCEMENT_DAYS)
    cutoff = (datetime.combine(ctx.today, datetime.min.time()) - timedelta(days=RECENT_ANNOUNCEMENT_DAYS)).isoformat()
    watch = set(ctx.watchlist.stocks)
    anns = sorted(
        (a for a in anns if a.get("symbol") in watch and a["published_at"][:19] >= cutoff),
        key=lambda a: a["published_at"],
        reverse=True,
    )
    news = _recent(ctx.settings.store_dir / "news", ctx.today, RECENT_ANNOUNCEMENT_DAYS)
    news = sorted(
        (n for n in news if n.get("cluster_id", n["id"]) == n["id"] and n["published_at"][:19] >= cutoff),
        key=lambda n: n["published_at"],
        reverse=True,
    )
    sizes: dict[str, int] = {}
    for n in _recent(ctx.settings.store_dir / "news", ctx.today, RECENT_ANNOUNCEMENT_DAYS):
        sizes[n.get("cluster_id", n["id"])] = sizes.get(n.get("cluster_id", n["id"]), 0) + 1
    for n in news:
        n["cluster_size"] = sizes.get(n["id"], 1)
    digest = {
        "date": ctx.day,
        "generated_at": store.now_utc(),
        "mode": ctx.settings.mode,
        "stale": stale,
        "failed_steps": list(ctx.failed),
        "watchlist": {"stocks": ctx.watchlist.stocks, "benchmark": ctx.watchlist.benchmark},
        "tested": len(ctx.tested),
        "alerts": [a for a in ctx.alerts if a["move_alert"]],
        "volume_flags": [a for a in ctx.alerts if a["volume_flag"] and not a["move_alert"]],
        "funds": ctx.fund_records,
        "announcements": anns[:30],
        "news": [n for n in news if n.get("symbols")][:30] + [n for n in news if not n.get("symbols")][:10],
    }
    if ctx.settings.is_local:
        digest["goals"] = store.read_json(ctx.settings.store_dir / "goals" / "latest.json")
    store.write_json(ctx.settings.store_dir / "digest" / "latest.json", digest)
    return f"digest for {ctx.day}"


STEPS = [
    step_prices,
    step_funds,
    step_announcements,
    step_news,
    step_alerts,
    step_explanations,
    step_lab,
    step_goals,
    step_digest,
]


def run(ctx: Context) -> int:
    t0 = time.monotonic()
    for s in STEPS:
        s(ctx)
    store.update_status(
        ctx.settings.store_dir, "daily_job", not ctx.failed, f"failed steps: {ctx.failed}" if ctx.failed else ""
    )
    log.info("daily job finished in %.1fs; failed steps: %s", time.monotonic() - t0, ctx.failed or "none")
    return 1 if ctx.failed else 0


def fixture_fetcher(fixtures: Path) -> Fetch:
    """Map URLs to recorded files: feeds/<basename> for RSS, mf/<code>.json for mfapi."""

    def fetch(url: str) -> bytes:
        if url.startswith(mf.MFAPI):
            return (fixtures / "mf" / f"{url.rsplit('/', 1)[-1]}.json").read_bytes()
        name = url.rstrip("/").rsplit("/", 1)[-1].split("?")[0] or "index"
        path = fixtures / "feeds" / name
        if not path.exists():
            raise FileNotFoundError(f"no fixture for {url}")
        return path.read_bytes()

    return fetch


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--local", action="store_true", help="local mode: personal watchlist, ~/.lakshya/store")
    ap.add_argument("--fixtures", type=Path, help="offline run on recorded fixtures")
    ap.add_argument("--today", type=date.fromisoformat, help="override today's date (YYYY-MM-DD)")
    args = ap.parse_args(argv)
    if args.local:
        os.environ["LAKSHYA_MODE"] = "local"
    settings = get_settings()
    feeds = load_feeds(settings)
    today = args.today or date.today()

    if args.fixtures:
        provider: PriceProvider = CSVProvider(args.fixtures / "prices.csv")
        fetch = fixture_fetcher(args.fixtures)
        client = None
    else:
        from lakshya.ingest.http import CachedClient

        provider = YFinanceProvider()
        client = CachedClient()
        fetch = client.get_bytes
    try:
        ctx = Context(settings, load_watchlist(settings), provider, fetch, today, feeds)
        if not args.fixtures and not args.today:
            ctx.open_session = open_session_date(datetime.now(IST))
        return run(ctx)
    finally:
        if client:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
