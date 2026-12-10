# Data

Every dataset, where it comes from and how it gets here. `data/raw/manifest.json` records each fetched or manually
downloaded file with its source URL, retrieval date and terms note.

## Fetched automatically

| Data | Source | How | Stored |
| --- | --- | --- | --- |
| Mutual fund NAVs | AMFI, via [mfapi.in](https://www.mfapi.in/) (free JSON, no key) | `ingest/mf.py` (response shape checked on every call) | planner: `data/planner/`; watchlist funds: `data/store/funds/latest.json` |
| CPI, base 2012 | MoSPI eSankhyiki API (`api.mospi.gov.in`) | `python -m lakshya.jobs.fetch_cpi` | `data/raw/cpi/` (not committed) → `data/planner/cpi_monthly.csv` |
| Stock prices | Yahoo Finance via yfinance (unofficial; personal and educational use) | `ingest/prices.py`, one batched download a day | `data/store/prices/YYYY-MM.csv` |
| NSE announcements | NSE's official RSS feeds (`config/news_feeds.toml`) | `ingest/announcements.py`; never scrapes NSE pages | `data/store/announcements/YYYY-MM.jsonl` |
| Headlines | Publisher RSS feeds (`config/news_feeds.toml`); Google News RSS only in local mode | `ingest/news.py`: headline + link only | `data/store/news/YYYY-MM.jsonl` |

All network access goes through `ingest/http.py`. It uses one client with the User-Agent `Lakshya/1.0 (+repo URL)`,
timeouts, 3 retries with backoff and an on-disk cache keyed by URL + date. It makes at most one request per second per
host, and skips a host for the rest of the run if it is unreachable.

## Manual downloads (the owner)

| File | Where to get it | Put it at | Then |
| --- | --- | --- | --- |
| CPI Combined General, **base 2024** (Jan 2026 onwards) | MoSPI CPI press releases / [eSankhyiki](https://esankhyiki.mospi.gov.in/) | `data/raw/cpi/cpi_2024.csv` (`month,index`, `month` = `YYYY-MM`) | add a `[[series]]` entry **last** in `data/raw/cpi/series.toml`, with `linking_factor` only if there is no overlap and MoSPI publishes an official factor; rebuild the planner data |
| **CPI-IW** All-India (Labour Bureau), 2006–2010 | [labourbureau.gov.in](https://labourbureau.gov.in/) | `data/raw/cpi/cpi_iw.csv` (`month,index`) | add a `[[series]]` entry **first** in `series.toml`; rebuild. It must overlap the 2011–2012 back series |
| **NSE equity list** `EQUITY_L.csv` | nseindia.com → Market data → Securities available for trading (in a browser) | `data/raw/EQUITY_L.csv` | `python -m lakshya.news.entities --seed-nse data/raw/EQUITY_L.csv` |
| **Loughran–McDonald Master Dictionary** (CSV) | [sraf.nd.edu](https://sraf.nd.edu/loughranmcdonald-master-dictionary/) | `data/raw/lm/LoughranMcDonald_MasterDictionary.csv` | the lexicon baseline turns on automatically |
| **Labelled headlines** | label 200 recent headlines yourself (`data/raw/README.md`) | `data/raw/labelled_headlines.csv` | `python -m lakshya.jobs.evaluate_sentiment --write-methods` |

`data/raw/cpi/series.toml` is written by `fetch_cpi`. With all three CPI files in place it reads:

```toml
[[series]]
name = "CPI-IW (Labour Bureau, All-India), proxy"
file = "cpi_iw.csv"

[[series]]
name = "CPI Combined General, base 2012=100, back series (MoSPI)"
file = "cpi_2012_back.csv"

[[series]]
name = "CPI Combined General, base 2012=100 (MoSPI)"
file = "cpi_2012_current.csv"
linking_factor = 1.0

[[series]]
name = "CPI Combined General, base 2024=100 (MoSPI)"
file = "cpi_2024.csv"
```

## Committed data

- `data/planner/` (built by `jobs/build_planner_data.py`): `monthly_returns.csv`, `cpi_monthly.csv`, `meta.json`,
  `calibration.json`.
- `data/store/` (written by the daily job, committed by GitHub Actions): prices, announcements, news, alerts,
  `funds/latest.json`, `digest/latest.json`, `lab/summary.json`, `status.json`.

## Storage formats

- `prices/YYYY-MM.csv`: `date,symbol,open,high,low,close,adj_close,volume`, deduplicated on (date, symbol)
- `announcements/YYYY-MM.jsonl`: `id, published_at (IST), symbol, company, title, link, feed`
- `news/YYYY-MM.jsonl`: `id, published_at, source, title, link, symbols[], cluster_id, score, label, p_pos, p_neg,
  p_neu` (+ `lex_score` when the LM dictionary is present)
- `alerts/YYYY-MM.jsonl`: `date, symbol, r, r_market, beta, AR, sigma, z, p, bh_pass, volume_M, move_alert,
  volume_flag, explanations[]`
- `status.json`: last attempt, last success and ok/failed per source

Writes are atomic (temp file + rename). Only `lakshya/store.py` reads or writes these files.

## Personal data (local mode)

`~/.lakshya/config.toml` (watchlist, goals and holdings) and `~/.lakshya/store/` live outside the repository and are
never committed.
