# BUILD_SPEC — Lakshya

**This file is the complete brief ("project bible") for building Lakshya from scratch.** It holds the product, every decision,
every algorithm with its parameters, the data sources, the storage layout, the pages, the tests, the deployment, and the
definition of done. Build exactly this. Where something here turns out to be wrong or impossible, choose the most
conservative option, write it down in `docs/DECISIONS.md`, and mention it in your final summary.

Human-readable plan with diagrams and sources:
https://claude.ai/artifact/948f9d4f-2ffc-43ed-acd8-77e23c59909e ("Stock project revamp: goal planner and watchlist monitor").

---

## 0. How to work (instructions for Claude Code)

1. Read the whole file before writing code.
2. **Never invent data.** No made-up NAVs, CPI values, prices, headlines, scheme codes or statistics, not even as
   placeholders in the app. Tests use clearly synthetic fixtures under `tests/fixtures/`. If a real file can't be
   downloaded from this machine, build the loader, add the file to the manifest (section 5), and list in your final
   summary exactly what the owner must download and where to put it.
3. Work through the phases in section 13 in order, running the checks at the end of each phase. Commit at each checkpoint
   with a clear message. Don't push.
4. Stack is fixed: **Python 3.12** for everything server-side, **plain HTML, CSS and vanilla JS** for pages (no React, no
   bundler, no npm build). One vendored chart library is allowed (section 9).
5. Prefer small, pure, tested functions. Every formula in section 6 gets a unit test with a hand-checked answer.
6. Finish by running section 12 (definition of done) and reporting results, including anything unverified.

---

## 1. Product

**Lakshya** ("goal") is an open-source investing companion for Indian investors with two modules and a lab:

1. **Goal & SIP planner** — "I invest ₹15,000/month, stepping up 10% a year. What's my chance of reaching ₹50 lakh in
   today's money in 12 years?" Answers with a probability and a range, by replaying real Indian market and inflation
   history thousands of times. Never assumes a fixed return.
2. **Watchlist monitor** — a once-a-day digest of what was *statistically unusual* for each watched stock or fund
   (after removing the market's move), with the matching NSE announcement or headlines next to it.
3. **Insights lab** — tests, on data the app has collected itself, whether headline sentiment was followed by abnormal
   returns. Publishes the answer with its sample size, including "no effect".

### 1.1 What's new (keep claims modest and accurate)

Existing tools already offer Monte Carlo planners (e.g. Freefincal's spreadsheet), watchlist alerts (e.g. Trendlyne) and
sentiment indicators (e.g. Tickertape). Lakshya's differences, which the README must state as "none of the tools we
checked (Dec 2026)" — never "no one else":

| Area | Common approach | Lakshya |
| --- | --- | --- |
| SIP planning | One fixed return typed in by the user (Groww, Zerodha, INDmoney calculators), or random draws from a statistical distribution | Block-bootstrap of **real** index-fund NAVs (net of fees) **jointly** with CPI inflation; after-tax; in today's rupees |
| Planner proof | None | Public **calibration page**: simulated 10–90% band vs every real historical 10-year SIP outcome |
| Alerts | Fixed % thresholds (e.g. ±5/10/15%) | Market-adjusted, volatility-scaled, with false-discovery-rate control across the watchlist |
| Explanation | Separate feeds | Each alert carries the matching NSE announcement / headlines |
| Sentiment | Shown, never validated | Self-auditing event study on the user's own stocks |
| Goal + market | Separate apps | Digest shows how the market moved the goal's success probability |
| Trust | Closed, often sells products | Open source, recommends nothing, holdings stay on the user's machine |

### 1.2 Non-goals (do not build)

Price prediction of any kind; buy/sell/hold signals; fund or stock recommendations; user accounts; email/Telegram
delivery; intraday data; options/F&O; anything that places orders.

---

## 2. Fixed decisions

| Decision | Choice |
| --- | --- |
| Name | Lakshya |
| Stock prices | **yfinance**, behind a `PriceProvider` interface (section 5.4) so it can be swapped later. Upstox was considered and rejected: its access tokens expire at 3:30 AM daily, there is no refresh token, and SEBI-aligned rules require a manual daily login, which breaks an unattended job |
| Mutual fund NAVs | AMFI data via mfapi.in (free JSON, no key), with AMFI's own daily file as fallback |
| Inflation | MoSPI CPI (All-India, Combined, General), chain-linked across base years |
| Announcements | NSE corporate announcement RSS feeds (official). Never scrape nseindia.com pages: NSE's circular says scripts that download or scrape its website are not permitted |
| News | Publisher RSS feeds, headline + link only. Google News RSS is **personal-use only** — allowed only in local mode (`LAKSHYA_MODE=local`), never in the public deployment |
| Sentiment model | Existing model: `tahp0604/finbert-sentfin` (FinBERT fine-tuned on SEntFiN, Indian headlines). Before using it, read its model card **license**; if it's missing or non-permissive, fall back to `ProsusAI/finbert` and record why in `docs/DECISIONS.md`. Baseline: Loughran–McDonald word list |
| Digest delivery | Web page only |
| Hosting | **Render** free web service for the site; **GitHub Actions** cron for the daily job, which commits the day's data files to the repo; Render auto-deploys on each push, so the site always shows the latest committed data |
| Public vs personal | Public site uses a **sample watchlist** (config file, e.g. 10–15 large NIFTY 50 stocks + 3 index/debt funds). Personal holdings are only ever used in local mode and stored outside git (`~/.lakshya/`) |
| Old code | Delete all of it (section 13, phase 0). Keep `.git` history |

### 2.1 Why this hosting works (and its limits)

- Render free web services sleep after 15 minutes idle (first visit then takes ~1 minute) and lose local files on
  restart. So the web app must be **read-only and stateless**: it reads committed data files, writes nothing.
- GitHub disables scheduled workflows in public repos after 60 days with no repository activity. The daily job's own
  data commit counts as activity, which keeps the schedule alive. Still add a monthly `workflow_dispatch`-able
  keepalive check that fails loudly if the last data commit is older than 7 days.
- FinBERT and other heavy work (torch) run **only in GitHub Actions or locally**, never on Render (512 MB RAM). The web
  app's requirements must not include torch or transformers.

---

## 3. Rules the product must follow (SEBI and honesty)

Not legal advice; these are design constraints.

- **No advice, no return claims.** Never name a fund or stock to buy. Index/debt funds are used only as historical data
  sources, labelled "data source", not "recommended". Never say "you will get X%". Every projection is labelled
  **"Based on past data. Not a prediction or a guarantee."**
- **No buy/sell language** anywhere in the monitor. It reports what moved, by how much versus normal, and what was
  announced.
- **Tax is illustrative**: show the rule used, its date, and "Confirm with a tax professional".
- **Credit sources** in the footer: AMFI, mfapi.in, MoSPI, NSE, Yahoo Finance (via yfinance; "unofficial, for personal
  and educational use"), and each news publisher linked from its headline.
- **Show limits on screen** (section 10.4).
- Footer disclaimer (exact): "Lakshya is an educational tool. It does not provide investment advice and is not registered
  with SEBI. Past performance does not indicate future results."

---

## 4. Architecture and repository layout

```
Sources ──► Daily job (GitHub Actions, 19:00 IST weekdays) ──► data/store/*.csv|jsonl (committed) ──► Render web app (FastAPI, read-only) ──► Pages
 AMFI/mfapi, MoSPI (manual), NSE RSS, yfinance, publisher RSS      fetch · clean · match · dedupe · score · detect                       planner API, digest, lab
```

```
lakshya/  (repo root = current project folder)
├── lakshya/                     # Python package
│   ├── config.py                # settings, modes, paths, sample watchlist loader
│   ├── ingest/  mf.py  cpi.py  prices.py  announcements.py  news.py  http.py (cached client)
│   ├── planner/ returns.py  bootstrap.py  simulate.py  tax.py  solver.py  xirr.py  calibrate.py
│   ├── monitor/ market_model.py  ewma.py  scores.py  fdr.py  digest.py
│   ├── news/    entities.py  simhash.py  sentiment.py  lexicon.py
│   ├── lab/     event_study.py
│   ├── store.py                 # read/write the data/store files
│   └── jobs/    daily.py  build_planner_data.py  evaluate_sentiment.py
├── app/                         # FastAPI app (read-only)
│   ├── main.py  routes_planner.py  routes_digest.py  routes_lab.py
│   └── static/  index.html  plan.html  digest.html  lab.html  calibration.html  about.html
│                css/styles.css  js/*.js  vendor/chart.umd.min.js
├── config/      sample_watchlist.toml  news_feeds.toml  aliases.csv
├── data/
│   ├── raw/     manifest.json + manually downloaded files (CPI, entity lists, …)
│   ├── planner/ monthly_returns.csv  cpi_monthly.csv  meta.json   (built, committed)
│   └── store/   prices/YYYY-MM.csv  announcements/YYYY-MM.jsonl  news/YYYY-MM.jsonl  alerts/YYYY-MM.jsonl  lab/summary.json
├── tests/       unit tests + fixtures/ (synthetic, recorded feed responses)
├── notebooks/   calibration.ipynb (optional, mirrors calibrate.py)
├── docs/        METHODS.md  DATA.md  DECISIONS.md
├── .github/workflows/  ci.yml  daily.yml  keepalive.yml
├── render.yaml  requirements-web.txt  requirements-jobs.txt  requirements-dev.txt
├── pyproject.toml  README.md  CLAUDE.md  BUILD_SPEC.md  LICENSE (MIT)
```

---

## 5. Data sources (exact handling)

All network access goes through `ingest/http.py`: one `httpx.Client` with a descriptive User-Agent
(`Lakshya/1.0 (+repo URL)`), timeouts, 3 retries with exponential backoff, and an on-disk cache keyed by URL+date.
Never hammer a source: at most one request per second per host.

`data/raw/manifest.json` records, for every manually downloaded or fetched dataset: name, source URL, retrieved date,
licence/terms note, and the file path. The README links to it.

### 5.1 Mutual fund NAVs (planner + watchlist funds)

- Endpoint: `https://api.mfapi.in/mf/{scheme_code}` → JSON with `meta` and `data` (list of `{date: "dd-mm-yyyy", nav: "…"}`,
  newest first). Search: `https://api.mfapi.in/mf/search?q=…`. **Verify the response shape on first call** and fail with a
  clear error if it differs.
- Fallback: AMFI's daily NAV file (link on https://www.amfiindia.com/net-asset-value/nav-download).
- **Choosing planner data funds** (`jobs/build_planner_data.py --pick`): search mfapi for (a) a Nifty 50 **index fund**
  with the longest NAV history (regular plan growth is acceptable for history length; note that its expense ratio is
  higher than a direct plan), and (b) a **short-duration or liquid debt fund** with history back to at least 2006.
  Print the candidates with first/last NAV dates and let the owner confirm; store the chosen codes and names in
  `data/planner/meta.json`. Do not hard-code scheme codes you haven't verified via the API.
- Convert to **month-end NAV** (last available NAV in each calendar month), then monthly simple returns.
  Drop the first partial month. Flag any month with |return| > 40% for manual review (likely a data error or merger).

### 5.2 CPI inflation

- Source: MoSPI (https://esankhyiki.mospi.gov.in/ and monthly press releases). CPI All-India Combined General index.
  The base year moved to 2024 in 2026; the earlier series is base 2012 (from 2011–2013 depending on table).
- History before the base-2012 series begins: use **CPI-IW** (Labour Bureau, All-India) as a proxy, recorded as such in
  `meta.json`.
- These are **manual downloads** into `data/raw/cpi/` (CSV or Excel), listed in the manifest. `ingest/cpi.py` reads them.
- **Chain-linking:** for consecutive series A (old) and B (new) with an overlap period, scale A by
  `mean(B_overlap) / mean(A_overlap)` and use A only before B starts. If there is no overlap, link at the single adjacent
  month using the official linking factor if MoSPI publishes one; otherwise stop and report.
- Output `data/planner/cpi_monthly.csv`: `month, index, source_series`. Test that monthly inflation has no jump at the
  splice larger than the series' 99th-percentile monthly change.

### 5.3 NSE announcements

- Official RSS feeds listed at https://www.nseindia.com/rss-feed (announcements, financial results, board meetings,
  insider trading, corporate actions). Put the exact feed URLs in `config/news_feeds.toml` after checking the page by hand.
- Parse with `feedparser`. Store `id, published_at (IST), symbol (if present), title, link, feed`.
- NSE may block non-browser clients or cloud IPs. If a fetch fails, log it, keep yesterday's data, and show
  "Announcements unavailable today" on the digest. **Do not** work around blocks (no headless browsers, no rotating IPs).

### 5.4 Stock prices

```python
class PriceProvider(Protocol):
    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame: ...
    # columns: date, symbol, open, high, low, close, adj_close, volume
```

- `YFinanceProvider`: NSE symbols with `.NS` suffix; benchmark `^NSEI` (NIFTY 50). One batched download per day for the
  watchlist + benchmark, last 400 trading days on first run, then incremental. Pin the yfinance version.
- Store in `data/store/prices/YYYY-MM.csv`. Show "Prices last updated: <date>" on every page that uses them.
- If yfinance fails: keep previous data, mark the digest "stale", and exit the job with a non-zero code so the Actions
  run shows red.

### 5.5 News headlines

- `config/news_feeds.toml` lists publisher RSS feeds (business/markets sections of major Indian outlets). Check each
  feed's terms page by hand and note it beside the URL. Store only `id, published_at, source, title, link`. Never
  store or show full article text.
- Google News RSS search feeds are enabled only when `LAKSHYA_MODE=local`.

### 5.6 Entity (company-name) list

- Start with `config/aliases.csv`: `symbol, alias` (e.g. `RELIANCE, Reliance Industries`, `RELIANCE, RIL`).
- Seed it from (a) the NSE equity list CSV, downloaded **manually** by the owner, and (b) SEntFiN 1.0's entity database if
  its licence allows; record both in the manifest. Hand-curate aliases for the sample watchlist.

---

## 6. Algorithms (exact)

### 6.1 Returns and XIRR

- Monthly simple return `r_t = NAV_t / NAV_{t-1} − 1` on month-end NAVs.
- `xirr(cashflows: list[(date, amount)]) -> float`: Newton's method on the annualised NPV with day-count/365, falling back
  to bisection on [-0.99, 10] if Newton doesn't converge in 50 iterations. Raise if all cash flows have the same sign.

### 6.2 Planner data table

`data/planner/monthly_returns.csv`: `month, r_equity, r_debt, infl` (all monthly simple rates; `infl = CPI_t/CPI_{t-1} − 1`),
using only months where all three exist. `meta.json` records fund codes/names, CPI series used, first/last month, row
count and build date. Built by `jobs/build_planner_data.py` and committed; the web app only reads it.

### 6.3 Stationary bootstrap (Politis & Romano 1994)

- Resample **rows** (all three columns together) to keep their joint behaviour.
- Expected block length `b`: `arch.bootstrap.optimal_block_length` (Politis–White 2004 with the Patton–Politis–White 2009
  correction) on each column; take the **maximum** of the stationary-bootstrap estimates; round; clamp to [3, 24] months.
  Store `b` in `meta.json`.
- Generation for one path of length `T`: start at a uniform random row; at each step, with probability `p = 1/b` jump to
  a new uniform random row, otherwise take the next row (wrapping around circularly).
- Vectorised: generate all `N × T` index arrays at once with NumPy (`N = 10_000` default). Seeded `np.random.Generator`;
  the seed is part of the request so results are reproducible.

### 6.4 Monthly simulation

Inputs: `goal_today` (₹), `years`, `current_corpus` (₹, split by the same weights), `sip_month1` (₹), `step_up` (annual %),
`w_equity` (0–1; `w_debt = 1 − w_equity`), `slab_rate` (for debt gains, default 30%), `cautious` (bool), `seed`.

For month `t = 0 … T−1` (T = 12 × years), contributions at the **start** of each month:

```
SIP_t = sip_month1 × (1 + step_up)^(floor(t / 12))
E ← E + w_e × SIP_t ;  D ← D + w_d × SIP_t ;  cost_basis_E += w_e × SIP_t ; cost_basis_D += w_d × SIP_t
E ← E × (1 + r_e[t]) ;  D ← D × (1 + r_d[t])
deflator ← deflator × (1 + infl[t])
every 12th month: rebalance E, D to target weights (rebalancing trades are tax-ignored; note in METHODS.md)
```

- `cautious`: before simulating, convert each sampled equity return to log form, subtract `ln(1.02)/12`, convert back
  (≈ 2 percentage points a year lower).
- **Tax at the end** (illustrative, single redemption in the goal year):
  equity tax = `0.125 × max(0, (E − cost_basis_E) − 125_000)`; debt tax = `slab_rate × max(0, D − cost_basis_D)`.
  Rules dated in `docs/METHODS.md` (LTCG 12.5% above ₹1.25 lakh; unchanged in Budget 2026; debt funds bought after
  1 Apr 2023 taxed at slab). Rebalancing makes cost basis approximate; say so.
- **Real final value** = `(E + D − tax) / deflator`.
- Outputs: success probability `mean(real_final ≥ goal_today)`; percentiles P10/P25/P50/P75/P90 of the real value at each
  year-end (for the fan chart); median total invested; and a fixed-rate comparison: the same plan at a constant 12% p.a.
  nominal with 6% inflation, labelled "What a typical fixed-rate calculator would say".

### 6.5 Goal solver

`required_sip(target_prob=0.8, …)`: bisection on `sip_month1` in `[0, goal_today]`, reusing the **same** sampled index
arrays every iteration (common random numbers) so the answer is stable; stop when the probability is within 0.005 of
target or after 20 iterations. Report "not reachable" if even the upper bound fails.

### 6.6 Bad-timing test

Find the worst historical 24-month equity window (lowest cumulative return) in the data table. For each path, overwrite
the last 24 months with that window's rows (all columns). Report the success probability under this stress.

### 6.7 Calibration (the trust page)

For every start month `s` such that 120 months of data exist: run a real ₹10,000/month SIP with the user-default mix
(70/30, annual rebalance) through the **actual** sequence and record the real final value per ₹ invested. Then run the
simulator for 120 months with the same plan. Show: histogram of real outcomes vs simulated P10–P90 band, the share of
real outcomes inside the band (≈80% expected), and a note that overlapping windows are not independent and the real
sample is small. Computed in `jobs/build_planner_data.py`, saved to `data/planner/calibration.json`.

### 6.8 Monitor — unusual moves

For each stock with ≥ 120 trading days of history (use up to 250):

1. **Market model (MacKinlay 1997):** OLS of daily stock return on NIFTY return over the estimation window ending
   yesterday → α, β. Abnormal return `AR_t = r_t − (α + β r_m,t)`.
2. **EWMA volatility (RiskMetrics, λ = 0.94):** on the residual series, `σ²_t = λσ²_{t−1} + (1−λ)ε²_{t−1}`, seeded with
   the sample variance of the first 30 residuals.
3. **Score** `z_t = AR_t / σ_t`. Two-sided p-value from the standard normal.
4. **False discovery control (Benjamini–Hochberg 1995):** across all of today's tests on the watchlist, at q = 0.10.
5. Alert only if BH-significant **and** |AR_t| ≥ 1.5% (avoids "unusual" tiny moves in very quiet stocks).
6. **Volume:** modified z-score with median and MAD over the previous 60 days,
   `M = 0.6745 × (v_t − median) / MAD`; flag when `M ≥ 3.5`. Volume flags are shown but don't need BH.
7. **Funds:** daily NAV change z-score against the fund's own EWMA volatility (no market model); flag at |z| ≥ 3.

Each alert record: `date, symbol, r, r_market, beta, AR, sigma, z, p, bh_pass, volume_M, explanations[]`.

### 6.9 Explanations

For each alert, attach announcements and news clusters about that symbol published in the 24 hours before the close
(15:30 IST) on the alert day, most recent first, at most 3.

### 6.10 News pipeline

- **Normalise** titles: lower case, strip punctuation and the source suffix ("- Economic Times").
- **Entity matching:** whole-word, case-insensitive match of aliases; longest alias wins; ignore aliases shorter than 3
  characters unless they're the exact NSE symbol in upper case. A headline can map to several symbols.
- **SimHash (Charikar; Manku et al. 2007):** 64-bit fingerprint over word 3-shingles (hash: first 8 bytes of BLAKE2b).
  Two headlines are the same story if Hamming distance ≤ 3 and they're within 72 hours. Group with union-find; the
  cluster's representative is its earliest headline. Store `cluster_id`.
- **Sentiment:** run the chosen model on each cluster representative; store `label, p_pos, p_neg, p_neu` and
  `score = p_pos − p_neg`. Max length 64 tokens, batch 32, CPU. Lexicon baseline score = (pos − neg) / (pos + neg + 1)
  using Loughran–McDonald lists.
- **Evaluation** (`jobs/evaluate_sentiment.py`): accuracy and macro-F1 for model and lexicon on (a) the SEntFiN test split
  (if licence permits download) and (b) `data/raw/labelled_headlines.csv` — 200 recent headlines the owner labels by hand
  (create the empty template with columns `title,label` and instructions). Write results to `docs/METHODS.md`.
  Never print an F1 you didn't compute.

### 6.11 Insights lab — event study

- **Events:** one per (symbol, trading day): a news cluster with |score| ≥ 0.5 (classified positive/negative), or an
  NSE announcement (by feed type). Event day 0 = the first trading day whose close is after publication.
- Estimation window [−250, −30] trading days; event window [−1, +5]. CAR over [0, +1] and [−1, +5].
- Average CAR by group; cross-sectional t-test; **permutation test** (2,000 draws of random event dates per symbol from
  non-event days); **placebo** CAR over [−10, −2] (should be ~0).
- Show conclusions only when a group has ≥ 50 events; otherwise show "Collecting data: N of 50 events".
- Output `data/store/lab/summary.json` plus per-day average CAR curves for the chart.

### 6.12 Goal + market link (local mode only)

If the owner's holdings and goals are configured in `~/.lakshya/`, the digest re-runs the planner with today's actual
corpus and shows the change in success probability since the last month-end and the SIP that restores the previous level.

---

## 7. Storage formats

Text files only (small daily diffs, readable in git):

- `data/store/prices/YYYY-MM.csv` — `date,symbol,open,high,low,close,adj_close,volume`
- `data/store/announcements/YYYY-MM.jsonl` — one JSON object per item
- `data/store/news/YYYY-MM.jsonl` — `id,published_at,source,title,link,symbols[],cluster_id,score,label,p_pos,p_neg,p_neu`
- `data/store/alerts/YYYY-MM.jsonl` — alert records (section 6.8)
- `data/store/digest/latest.json` — what the digest page renders
- `data/store/lab/summary.json`
- `data/store/status.json` — last successful run time per source, used for "last updated" and staleness banners

`store.py` is the only module that reads or writes these. Writes are atomic (write temp file, then rename). Deduplicate on
`id` / `(date, symbol)` when appending.

---

## 8. Daily job (`lakshya/jobs/daily.py`)

Order: prices → announcements → news (match, dedupe, score) → alerts → explanations → lab update → digest → status.
Each step logs counts and timing; a failing step marks its source stale but the job continues; exit non-zero if any
step failed. Runs in under 10 minutes on a GitHub-hosted runner.

---

## 9. Web app and pages

FastAPI app, **read-only**, serving static pages and a JSON API. The planner simulation runs on request (10,000 paths ×
up to 360 months, NumPy, target < 1.5 s and < 200 MB RAM; cap `years` at 30 and `N` at 10,000).

API:
- `POST /api/plan` → section 6.4 outputs (+ 6.6 stress, + fixed-rate comparison). Validate inputs with Pydantic
  (ranges: goal ₹10,000–₹100 crore, years 1–30, SIP ₹0–₹10 lakh, step-up 0–25%, equity weight 0–1).
- `POST /api/plan/solve` → 6.5.
- `GET /api/calibration`, `GET /api/digest`, `GET /api/lab`, `GET /api/status`, `GET /healthz`.

Pages (plain HTML/CSS/JS; one vendored chart library, **Chart.js UMD** saved in `app/static/vendor/`, no CDN):
- **Home**: what Lakshya is, the two modules, the disclaimer.
- **Plan my goal**: form → probability in large text ("68 out of 100 simulated futures reach your goal"), fan chart
  (P10–P90 band, P25–P75 band, median line) in today's rupees, the fixed-rate comparison line, "SIP needed for an 80%
  chance", bad-timing result, "cautious future" toggle, and a "How this works" panel.
- **Calibration**: section 6.7 chart and plain-language reading.
- **Daily digest**: date, staleness banner if needed, alerts (symbol, move vs normal in words — "3.4× its usual move,
  after removing the market's move" — and explanations with links), then announcements for the watchlist, then news
  clusters with sentiment tags labelled "tone of the headline, not a forecast".
- **Insights lab**: event-study chart (average CAR from −1 to +5 with a 95% band), sample sizes, permutation p-value,
  placebo result, and one plain sentence.
- **About / methods**: data sources with credits and dates, limits, disclaimer, link to the repo.

Accessibility: semantic HTML, labels on every input, keyboard-usable, colour never the only cue, readable at 360 px.
Security: no `innerHTML` with data; set a Content-Security-Policy header allowing only `'self'`.

---

## 10. Testing

### 10.1 Unit tests (pytest; no network — use fixtures and recorded responses)

- XIRR matches known cash-flow examples; raises on single-sign flows.
- SIP simulator with zero volatility and a constant 1%/month return equals the closed-form future value of an annuity-due.
- Step-up applies once per 12 months; rebalancing restores weights.
- Tax: gains ≤ ₹1.25 lakh pay 0; ₹2.5 lakh equity gains pay 12.5% × ₹1.25 lakh.
- Bootstrap: mean run length ≈ b (±10% over large samples); output rows are real rows; same seed → identical output.
- CPI chain-link: synthetic two-series example scales correctly; no jump at the splice.
- Solver: returned SIP gives target probability within 1 percentage point; "not reachable" case.
- Market model recovers known α, β on synthetic data; EWMA recursion matches a hand-computed sequence.
- BH: matches a worked textbook example; on pure-noise synthetic watchlists the false-alarm share is ≈ q or lower.
- Detector catches planted 5σ shocks in synthetic data.
- Modified z-score: matches a hand-computed example.
- SimHash: identical titles → distance 0; near-duplicates (one word changed) ≤ 3; unrelated titles > 3 (use hand-made
  fixtures); union-find clustering correctness.
- Entity matching: longest-alias rule, word boundaries, multi-symbol headlines.
- Event study: synthetic data with a planted +2% day-0 effect is detected; random dates give no effect; placebo ≈ 0.
- Store: atomic writes, deduplication.
- API: input validation, response schema, `/healthz`.

### 10.2 End-to-end

`tests/test_daily_e2e.py` runs the full daily job against recorded fixtures (prices CSV, RSS XML files) in a temp
directory and checks every output file. `tests/test_app_e2e.py` starts the app on fixture data and checks every page
returns 200 and every API returns a valid schema.

### 10.3 CI (`.github/workflows/ci.yml`)

On push/PR: install `requirements-web.txt` + `requirements-dev.txt`, run ruff and pytest (sentiment tests that need
torch are marked `@pytest.mark.slow` and run only in the jobs workflow or locally).

### 10.4 Limits shown in the UI (exact list for the About page)

- Indian market history in the data covers only about two decades; the bootstrap can only replay crashes that happened.
- Index-fund regular-plan NAVs include higher fees than direct plans.
- Tax is a single simplified redemption.
- Sentiment describes a headline's tone; it isn't a forecast.
- The lab's sample is small at first and comes from a self-selected watchlist.
- Stock prices come from an unofficial source and may occasionally be missing.

---

## 11. Deployment

### 11.1 Render (`render.yaml`)

```yaml
services:
  - type: web
    name: lakshya
    runtime: python
    plan: free
    buildCommand: pip install -r requirements-web.txt
    startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT
    healthCheckPath: /healthz
    autoDeploy: true
    envVars:
      - key: LAKSHYA_MODE
        value: public
      - key: PYTHON_VERSION
        value: 3.12.7
```

`requirements-web.txt`: fastapi, uvicorn, pydantic, numpy, pandas (no torch, transformers, yfinance or arch at runtime —
the bootstrap block length is precomputed into `meta.json`).

### 11.2 GitHub Actions

- `daily.yml`: cron `30 13 * * 1-5` (19:00 IST, after market close) + `workflow_dispatch`. Steps: checkout, set up Python
  3.12, cache pip and the Hugging Face model, install `requirements-jobs.txt` (CPU torch), run
  `python -m lakshya.jobs.daily`, then commit `data/store/` changes as `github-actions[bot]` with message
  `data: daily update YYYY-MM-DD` and push. `permissions: contents: write`.
- `keepalive.yml`: monthly; fails if `data/store/status.json` is older than 7 days.
- Monthly: re-run `build_planner_data.py` only after the owner refreshes CPI files (manual step documented in README).

### 11.3 Local mode

`LAKSHYA_MODE=local uvicorn app.main:app` plus `python -m lakshya.jobs.daily --local` reads the personal watchlist and
goals from `~/.lakshya/config.toml`, stores data in `~/.lakshya/store/`, and enables Google News RSS.

---

## 12. Definition of done

- [ ] Old code removed; new layout in place; `README.md`, `docs/METHODS.md`, `docs/DATA.md`, `docs/DECISIONS.md` written.
- [ ] `pytest -q` passes (excluding `slow`), and the `slow` sentiment tests pass locally if torch is installed.
- [ ] `ruff check` clean.
- [ ] Planner data built from **real** downloaded data, or the README lists precisely what the owner must download.
- [ ] Calibration page renders with real data (or clearly says data is missing).
- [ ] Daily job runs end-to-end on fixtures; one live run attempted and its result reported.
- [ ] `render.yaml`, `daily.yml`, `keepalive.yml`, `ci.yml` present and valid.
- [ ] No buy/sell/recommend language anywhere (`grep -riE "\b(buy|sell|recommend)" app/ lakshya/` reviewed by hand).
- [ ] Disclaimer and source credits on every page.
- [ ] Final summary lists: what was built, test counts, sentiment evaluation numbers (if computed), anything unverified,
      and the owner's manual steps.

---

## 13. Phases and commits

- **Phase 0 — clean slate.** Delete `api/`, `backend/`, `frontend/`, `frontend copy/`, `test_endpoint.py`, `vercel.json`,
  `Project-Details.txt`, old `tests/`, old `requirements.txt`; keep `.git`, `.gitignore` (rewrite it: add `.venv/`,
  `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `~` paths, `data/raw/*` except `manifest.json` and README). Do not
  touch `.venv/` contents (just ignore it). Scaffold the layout, pyproject, CI. **Commit:** "Start Lakshya: remove old
  predictor, scaffold project".
- **Phase 1 — planner.** 5.1, 5.2, 6.1–6.7, `/api/plan*`, Plan + Calibration pages. **Commit** after tests pass.
- **Phase 2 — monitor.** 5.3, 5.4, 6.8, 6.9, store, daily job (without news), Digest page, `daily.yml`. **Commit.**
- **Phase 3 — news & sentiment.** 5.5, 5.6, 6.10, evaluation script. **Commit.**
- **Phase 4 — lab & launch.** 6.11, 6.12 (local), Lab and About pages, `render.yaml`, `keepalive.yml`, README with the
  "What's new" table and limits. **Commit.**

---

## 14. References

Methods: Politis & Romano (1994) *The Stationary Bootstrap*, JASA 89(428); Politis & White (2004) *Automatic Block-Length
Selection for the Dependent Bootstrap*, Econometric Reviews 23(1), with Patton, Politis & White (2009) correction;
MacKinlay (1997) *Event Studies in Economics and Finance*, JEL 35(1); J.P. Morgan/Reuters (1996) *RiskMetrics Technical
Document*; Benjamini & Hochberg (1995) *Controlling the False Discovery Rate*, JRSS-B 57; Charikar (2002) SimHash; Manku,
Jain & Das Sarma (2007) *Detecting Near-Duplicates for Web Crawling*; Iglewicz & Hoaglin (1993) modified z-score.

Sentiment: Tetlock (2007) *Giving Content to Investor Sentiment*, JF 62; Loughran & McDonald (2011) dictionary; Malo et al.
(2014) Financial PhraseBank; Araci (2019) FinBERT; Sinha et al. (2022) *SEntFiN 1.0*, JASIST 73(9); Chari et al. (2023)
*Aggregate News Sentiment and Stock Market Returns in India*, JRFM 16(8).

Data and rules: AMFI NAV download; mfapi.in; MoSPI CPI releases (Oct 2026 release: base 2024); NSE RSS feeds; NSE circular
on scraping (2020); Google News terms (personal, non-commercial use); yfinance README (personal use; not affiliated with
Yahoo); Upstox token policy (daily expiry at 3:30 AM, no refresh token); Render free tier docs (sleep after 15 min,
ephemeral filesystem); GitHub Actions (scheduled workflows disabled after 60 days of inactivity in public repos);
SEBI circular on association with unregistered advisers (Jan 2025); Budget 2026 (LTCG unchanged).
