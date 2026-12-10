"""News step of the daily job: fetch -> match symbols -> dedupe/cluster -> score tone -> store (section 6.10)."""

from __future__ import annotations

import logging
from datetime import timedelta

from lakshya import store
from lakshya.ingest import news as news_mod
from lakshya.news.entities import EntityMatcher
from lakshya.news.lexicon import load_default
from lakshya.news.simhash import cluster, normalise, simhash

log = logging.getLogger(__name__)
LOOKBACK_DAYS = 4


def collect(ctx) -> tuple[list[dict], list[str]]:
    feeds = [(f["name"], f["url"]) for f in ctx.feeds.get("publisher", [])]
    if ctx.settings.is_local:
        matcher_aliases = _primary_aliases(ctx)
        feeds += [("Google News", news_mod.google_news_url(f'"{alias}"')) for alias in matcher_aliases]
    items, errors = {}, []
    for name, url in feeds:
        try:
            for rec in news_mod.parse_feed(ctx.fetch(url), name):
                items[rec["id"]] = rec
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
    return list(items.values()), errors


def _primary_aliases(ctx) -> list[str]:
    import csv

    first: dict[str, str] = {}
    with (ctx.settings.config_dir / "aliases.csv").open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            first.setdefault(r["symbol"], r["alias"])
    return [first.get(s, s) for s in ctx.watchlist.stocks]


def score(records: list[dict], lexicon) -> str:
    """Fill tone fields on cluster representatives that have none yet."""
    todo = [r for r in records if r["cluster_id"] == r["id"] and r.get("label") is None]
    if lexicon is not None:
        for r in records:
            if r.get("lex_score") is None:
                r["lex_score"] = round(lexicon.score(r["title"]), 4)
    from lakshya.news import sentiment

    if not todo:
        return "model: nothing to score"
    if not sentiment.available():
        return "model: torch/transformers not installed, tone not scored"
    for r, s in zip(todo, sentiment.score_texts([r["title"] for r in todo]), strict=True):
        r.update(s)
    return f"model: scored {len(todo)}"


def run_news(ctx) -> str:
    fresh, errors = collect(ctx)
    if errors and not fresh:
        raise RuntimeError("; ".join(errors)[:300])
    matcher = EntityMatcher.from_csv(ctx.settings.config_dir / "aliases.csv")
    watch = set(ctx.watchlist.stocks)
    for r in fresh:
        r["symbols"] = [s for s in matcher.match(r["title"]) if s in watch]
    fresh = [r for r in fresh if r["symbols"]]  # only headlines about watched stocks are kept

    months = {(ctx.today - timedelta(days=d)).strftime("%Y-%m") for d in range(LOOKBACK_DAYS + 1)}
    existing = store.read_partitioned(ctx.settings.store_dir / "news", months)
    cutoff = (ctx.today - timedelta(days=LOOKBACK_DAYS)).isoformat()
    recent = {r["id"]: r for r in existing if r["published_at"][:10] >= cutoff}
    for r in fresh:
        recent.setdefault(r["id"], r)
    pool = list(recent.values())
    for r in pool:
        r["fingerprint"] = simhash(normalise(r["title"], r.get("source")))
    ids = cluster(pool)
    for r in pool:
        r["cluster_id"] = ids[r["id"]]
        del r["fingerprint"]
    note = score(pool, load_default(ctx.settings.raw_dir))
    for r in pool:
        for k in ("label", "p_pos", "p_neg", "p_neu", "score"):
            r.setdefault(k, None)
    added = store.append_partitioned(ctx.settings.store_dir / "news", pool, ts_field="published_at")
    ctx.counts["news"] = added
    n_clusters = len({r["cluster_id"] for r in pool})
    return f"{len(fresh)} watchlist headlines fetched, {added} new, {n_clusters} stories; {note}" + (
        f"; feed errors: {len(errors)}" if errors else ""
    )
