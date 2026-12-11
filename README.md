# Lakshya (लक्ष्य)

**An open-source goal/SIP planner and watchlist monitor for Indian investors.** It recommends nothing, sells nothing
and has no accounts.

> Lakshya is an educational tool. It does not provide investment advice and is not registered with SEBI. Past
> performance does not indicate future results.

1. **Goal & SIP planner.** "I invest ₹15,000 a month, stepping up 10% a year. What's my chance of reaching ₹50 lakh in
   today's money in 12 years?" Lakshya replays real Indian index-fund, debt-fund and inflation history 10,000 times and
   answers with a probability and a range, after illustrative tax, in today's rupees. A public **calibration page**
   checks the simulated range against every real 10-year SIP in the data.
2. **Watchlist monitor.** A daily digest of what was *statistically unusual* for each watched stock or fund, after
   removing the market's move, with the matching NSE announcement or headlines alongside.
3. **Market overview.** NIFTY 50 and BSE SENSEX charts (candles or line, 1D–ALL). The public site shows end-of-day
   bars refreshed by the daily job. When you run Lakshya locally, the charts also show live intraday candles (1, 5 or
   15 minutes) that update themselves every 30 seconds while the market is open.
4. **Insights lab.** An event study, on data Lakshya collects itself, of whether headline tone was followed by unusual
   returns. It reports the sample size, and "no effect" is a valid answer.

## What's new

Monte Carlo planners (e.g. Freefincal's spreadsheet), watchlist alerts (e.g. Trendlyne) and sentiment indicators (e.g.
Tickertape) already exist. Lakshya's differences are the following; none of the tools we checked (Dec 2026) combine
them:

| Area | Common approach | Lakshya |
| --- | --- | --- |
| SIP planning | One fixed return typed in by the user (Groww, Zerodha, INDmoney calculators), or random draws from a statistical distribution | Block-bootstrap of **real** index-fund NAVs (net of fees) **jointly** with CPI inflation; after-tax; in today's rupees |
| Planner proof | None | Public **calibration page**: simulated 10–90% band vs every real historical 10-year SIP outcome |
| Alerts | Fixed % thresholds (e.g. ±5/10/15%) | Market-adjusted, volatility-scaled, with false-discovery-rate control across the watchlist |
| Explanation | Separate feeds | Each alert carries the matching NSE announcement / headlines |
| Sentiment | Shown, never validated | Self-auditing event study on the user's own stocks |
| Goal + market | Separate apps | Digest shows how the market moved the goal's success probability |
| Trust | Closed, often sells products | Open source, recommends nothing, holdings stay on the user's machine |

## Limits

- Indian market history in the data covers only about two decades; the bootstrap can only replay crashes that happened.
- Index-fund regular-plan NAVs include higher fees than direct plans.
- Tax is a single simplified redemption.
- Sentiment describes a headline's tone; it isn't a forecast.
- The lab's sample is small at first and comes from a self-selected watchlist.
- Stock prices come from an unofficial source and may occasionally be missing.

The current planner table covers **Feb 2011 – Dec 2025** (179 months). Adding CPI-IW and the base-2024 CPI extends it
(see "Owner's manual steps").

## How it works

```
Sources ──► Daily job (GitHub Actions, 19:00 IST weekdays) ──► data/store (committed) ──► Render web app (read-only) ──► pages
 mfapi.in, MoSPI, NSE RSS, yfinance, publisher RSS       fetch · clean · match · dedupe · score · detect      planner API, digest, lab
```

- `lakshya/`: the Python package (ingest, planner, monitor, news, lab, store, jobs)
- `app/`: the FastAPI app (read-only) and plain HTML/CSS/JS pages, with Chart.js vendored. The page shells come from
  `tools/build_pages.py` (edit it, then run `python tools/build_pages.py app/static`).
- `data/planner/`: the planner table built from real data; `data/store/`: the daily job's output
- `docs/METHODS.md` (every formula), `docs/DATA.md` (every source), `docs/DECISIONS.md` (deviations from the spec)
- `data/raw/manifest.json`: every downloaded dataset with source, date and terms

## Run it locally

Python 3.12.

```bash
python3.12 -m venv .venv312
```

```bash
source .venv312/bin/activate
```

```bash
pip install -r requirements-web.txt -r requirements-dev.txt
```

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. Tests and lint:

```bash
pytest -q
```

```bash
ruff check
```

The sentiment test needs torch: `pip install -r requirements-jobs.txt` (plus CPU torch), then `pytest -q -m slow`.

### Daily job

```bash
python -m lakshya.jobs.daily
```

It exits non-zero if any source failed (that source is marked stale and the rest still runs). Offline run on the
synthetic fixtures:

```bash
python -m lakshya.jobs.daily --local --fixtures tests/fixtures/daily --today 2026-12-10
```

### Local mode (your own watchlist and goals)

Create `~/.lakshya/config.toml`. Everything stays in `~/.lakshya/`, which is outside git.

```toml
[watchlist]
benchmark = "^NSEI"
stocks = ["INFY", "HDFCBANK"]

[[watchlist.funds]]
name = "My index fund"
scheme_code = "100822"   # check the code at https://api.mfapi.in/mf/search?q=...

[[goals]]
name = "Child's education"
goal_today = 5000000
goal_year = 2038
sip_month1 = 15000
step_up = 0.10
w_equity = 0.7
holdings = [{ scheme_code = "100822", units = 1000 }]
```

Then run these (Google News RSS is enabled only in this mode, for personal use):

```bash
python -m lakshya.jobs.daily --local
```

```bash
LAKSHYA_MODE=local uvicorn app.main:app
```

In local mode the market overview also shows **live intraday candles** for NIFTY 50 and SENSEX: 1-minute bars from
Yahoo Finance via yfinance (needs `requirements-jobs.txt`), fetched at most once a minute while the market is open
(09:15–15:30 IST), kept in memory only. They can be delayed by a few minutes (SENSEX was about 15 minutes behind in
testing), exchange holidays are not detected, and the data is for your personal use. The public site never shows it.

## Building the planner data

```bash
python -m lakshya.jobs.fetch_cpi
```

```bash
python -m lakshya.jobs.build_planner_data --pick
```

```bash
python -m lakshya.jobs.build_planner_data --equity 100822 --debt 101758
```

`--pick` lists candidate data funds with their history ranges. Choose a Nifty 50 index fund and a short-duration or
liquid debt fund, then build. Commit `data/planner/`. Re-run monthly, after refreshing the CPI files.

## Deployment

- **Render:** `render.yaml` defines a free web service (`requirements-web.txt`, with no torch, transformers, yfinance or
  arch) with `LAKSHYA_MODE=public`. It is read-only and redeploys on every push.
- **GitHub Actions:**
  - `daily.yml` runs at 19:00 IST on weekdays, installs CPU torch and the job requirements, runs the job, and commits
    `data/store/` as `data: daily update YYYY-MM-DD`.
  - `keepalive.yml` fails monthly if the data is more than 7 days old.
  - `ci.yml` runs ruff and pytest.

## Owner's manual steps

1. **Confirm the planner data funds.** They were chosen by the agent (see `docs/DECISIONS.md`); re-run `--pick` and
   rebuild if you prefer others.
2. **Download the CPI files the API doesn't serve** (base 2024 from Jan 2026; CPI-IW for 2006–2010) into
   `data/raw/cpi/`, update `series.toml`, and rebuild the planner data (`docs/DATA.md`).
3. **Download** NSE's `EQUITY_L.csv` (in a browser) and the Loughran–McDonald Master Dictionary into `data/raw/`
   (`docs/DATA.md`).
4. **Label 200 headlines** in `data/raw/labelled_headlines.csv`, then run
   `python -m lakshya.jobs.evaluate_sentiment --write-methods`.
5. **Read each publisher's RSS terms page** listed in `config/news_feeds.toml` before deploying publicly.
6. **Check the sentiment model licence** (MIT card, CC BY-NC-SA base model; `docs/DECISIONS.md`) and keep the
   deployment non-commercial.
7. **Connect Render** to the repository (Blueprint → `render.yaml`) and enable GitHub Actions with write permission.

## Credits

AMFI and mfapi.in (NAVs); MoSPI (CPI); NSE (announcements, official RSS); Yahoo Finance via yfinance (unofficial, for
personal and educational use; not affiliated with Yahoo); each publisher, linked from its headline; Chart.js (MIT);
FinBERT (Araci 2019; `ProsusAI/finbert`) and `tahp0604/finbert-sentfin` (SEntFiN 1.0, Sinha et al. 2022).

MIT licence. See `LICENSE`.
