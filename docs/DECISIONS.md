# Decisions and deviations

Where `BUILD_SPEC.md` turned out to be wrong, impossible or ambiguous, the most conservative option was chosen and
written down here. Dates are when the decision was made.

## Data

**Planner table starts in Feb 2011, not 2006 (2026-12-11).** mfapi.in NAV history for every Nifty 50 index fund and
every long-running debt fund begins in April 2006, but CPI Combined (base 2012) begins in January 2011. CPI-IW (Labour
Bureau) for 2006–2010 was not downloadable from this machine. Only months where all three columns exist are used, so
the table is 2011-02 to 2025-12 (179 months). Adding `data/raw/cpi/cpi_iw.csv` and listing it first in
`data/raw/cpi/series.toml`, then rebuilding, extends it to mid-2006 (including 2008).

**CPI came from MoSPI's official API, not a manual download (2026-12-11).** `api.mospi.gov.in` serves the base-2012
series (back series 2011–2012, current series 2013–Dec 2025). `python -m lakshya.jobs.fetch_cpi` stores it under
`data/raw/cpi/` and records it in the manifest. The back and current series share the same base (2012 = 100), so the
link factor is 1.0 and they are adjacent (Dec 2012 → Jan 2013), with no overlap. The splice passed the
99th-percentile jump check.

**Planner table ends Dec 2025 (2026-12-11).** The base-2012 series stops at December 2025. The base-2024 series that
replaced it from 2026 was not returned by the same API endpoint. Until the owner adds it by hand
(`data/raw/cpi/cpi_2024.csv`, see `docs/DATA.md`), 2026 is not in the table. If MoSPI publishes no overlap and no
official linking factor, `ingest/cpi.py` stops with an error rather than guessing (section 5.2).

**Planner data funds were chosen by the agent and need the owner's confirmation (2026-12-11).** The spec says the owner
confirms the `--pick` candidates. To ship a working site, the build used:
- equity: `100822` UTI Nifty 50 Index Fund – Regular Plan – Growth. It has the joint-longest live history (April 2006)
  and is a regular plan, so its fees are higher than a direct plan's (shown in the limits).
- debt: `101758` ICICI Prudential Short Term Fund – Regular Plan – Growth. It is a short-duration fund with history from
  April 2006. Most other candidates were liquid funds.

Both are labelled "data source (not a recommendation)". To change them, run
`python -m lakshya.jobs.build_planner_data --pick` and then rebuild with `--equity CODE --debt CODE`.

**Month-end handling.** The first month of NAV history is always dropped as partial. The current calendar month is also
dropped as incomplete.

**Calibration measure.** "Real final value per ₹ invested" is the inflation-adjusted, after-tax final value in rupees
of the SIP's start month, divided by the nominal rupees put in. With 179 months there are only 60 overlapping 10-year
windows (starting 2011-02 to 2016-01). The page says plainly that the sample is small and the windows are not
independent.

## Planner

**Fan chart values are "after tax if redeemed then".** At each year-end the chart shows `(E + D − tax)/deflator`, so
the last point matches the success test.

**Rebalancing cost basis.** When one side sells to rebalance, it keeps a proportional share of its cost basis and the
buyer adds the amount at cost. Rebalancing trades are not taxed (section 6.4); `METHODS.md` notes this.

**Fixed-rate comparison** is the same SIP and step-up at a single 12% a year for the whole portfolio, deflated at 6%,
with no tax. That is what a typical calculator does.

**Stress test for short plans.** For plans shorter than 24 months, the worst window of the plan's own length is used.

## Monitor

**NSE RSS is unreachable from this machine (2026-12-11).** `nsearchives.nseindia.com` timed out for scripted clients,
while the same feed opened in a browser. Per section 5.3 there is no workaround: the job logs the failure, keeps
earlier data and marks announcements stale, and the digest shows "Announcements unavailable today". The HTTP client
skips a host for the rest of a run after it times out on every retry, so a blocked NSE costs about a minute instead of
five. Whether GitHub's runners can reach it is unverified.

**Symbol for NSE announcements** comes from the attachment file name (e.g. `.../corporate/TITAN_10122026…pdf`). Where
that fails, the company name goes through the alias matcher and is kept only if it matches exactly one symbol.

**Volume flags** are stored with the alert records (flag `volume_flag`) and shown on the digest even without a
significant price move, as the spec allows.

**yfinance may not have the day's close immediately.** In a run at 00:35 IST, yfinance had a row for the previous
trading day with no values. The job drops empty bars and re-fetches the last 10 days on every run, so a late bar fills
in on the next run.

## News and sentiment

**SimHash near-duplicates (section 10.1 test).** With word 3-shingles and a 3-bit threshold, as specified, changing one
word in a 10–15-word headline moves the fingerprint by about 8–16 bits. One-word variants are therefore *not* merged.
The algorithm was kept exactly as specified because this errs towards never merging different stories. The unit test
checks what the method does guarantee: headlines that differ only in case, punctuation or the source suffix are within
3 bits, and unrelated headlines are not.

**Sentiment model and licences (2026-12-11).** The model card of `tahp0604/finbert-sentfin` declares the MIT licence,
but it is fine-tuned from `ProsusAI/finbert`, whose card says CC BY-NC-SA 4.0. The fallback in the spec carries that
same non-commercial licence, so falling back would not help. Lakshya is non-commercial and open source. It uses
`tahp0604/finbert-sentfin` (the Indian-headline fine-tune), credits both models, and should not be used commercially
without checking both licences. The model's self-reported F1 is not quoted anywhere as Lakshya's result.

**SEntFiN 1.0 was not downloaded.** Its licence could not be confirmed (no licence metadata, and the GitHub API was
rate-limited). Evaluation (a) on its test split is therefore skipped, as are the entity-database seed and the
evaluation numbers.

**Only headlines about watched stocks are stored**, to keep the daily git diff small. Unmatched headlines are dropped
right after matching.

**Business Standard feeds were excluded.** They returned HTTP 403 to a plain client, and blocks are never worked around.

**Publisher terms.** Every feed in `config/news_feeds.toml` was fetched successfully and its RSS terms page is listed.
Those pages were not read in full by the agent; the owner should review them before deploying publicly (README).

## Web app

**Caching.** Pages, scripts and styles are served with `Cache-Control: no-cache` (revalidated by ETag), so a deploy
shows up at once. The vendored Chart.js is cached for a week. API responses are `no-store`.

**Extra endpoint** `GET /api/plan/meta` returns the planner data's description for the About page.

## Development environment

The machine's default Python is 3.13, so development and tests used a separate Python 3.12 virtual environment created
with `uv`. The existing `.venv/` was not touched.

## Market overview (added 2026-12-11)

**Public site: NIFTY 50 and BSE SENSEX charts are end-of-day, not live.** `BUILD_SPEC.md` lists intraday data as a
non-goal. The Render app must also stay read-only and free of yfinance, and there is no free,
licensed live feed for NSE/BSE index ticks. The daily job therefore fetches daily OHLC bars for `^NSEI` and `^BSESN`
(list in `config/sample_watchlist.toml`, `indices`), and the home page draws them as candlesticks or a line. The page
says plainly that the data is not live. Index "volume" from Yahoo is meaningless (indices don't trade), so the chart
shows no volume pane.

**Local mode: live intraday candles (owner's decision, 2026-12-11; a deliberate change to the spec's intraday
non-goal).** The owner asked for live, self-updating candles. When `LAKSHYA_MODE=local`, `GET /api/indices/live`
fetches 1-minute bars and the last few daily bars per index from Yahoo Finance via yfinance
(`lakshya/ingest/intraday.py`), at most once a minute while the market is open (09:15–15:30 IST, Monday–Friday) and once
every 15 minutes otherwise. Results are cached in memory and never written to the store. The page polls every 30 seconds
(5 minutes when closed), pauses while the tab is hidden, and folds today's live bar into the daily chart. In public mode
the endpoint returns 404 and yfinance is never imported, so the Render app stays read-only and yfinance-free. Limits,
stated on the page: Yahoo's intraday data can be delayed (SENSEX ran about 15 minutes behind NIFTY in testing), exchange
holidays aren't detected, and the data is unofficial and for personal use, which is why it isn't served publicly
(public display of exchange data normally needs a licence). Every page also re-checks the end-of-day data every 5
minutes, so the public site updates after the daily job without a reload.

**Theme.** A dark dashboard theme with a sidebar, inspired by common Indian broker dashboards. No third-party logos,
fonts or assets are used. The page shells are generated by `tools/build_pages.py`.
