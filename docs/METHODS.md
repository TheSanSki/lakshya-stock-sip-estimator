# Methods

Lakshya is educational. Nothing here is investment advice, and every projection is **based on past data and is not a
prediction or a guarantee**.

## 1. Planner data

- **Equity and debt returns.** Month-end NAV (the last NAV in each calendar month) of two funds used only as *data
  sources*: an index fund tracking the Nifty 50 and a short-duration debt fund. Returns are monthly simple returns,
  `r_t = NAV_t / NAV_{t−1} − 1`, net of each fund's fees. Months with |return| > 40% are flagged for manual review
  (none were). The fund names are listed on the About page and in `data/planner/meta.json`.
- **Inflation.** CPI (All-India, Combined, General) from MoSPI, chain-linked across series:
  `old × mean(new_overlap)/mean(old_overlap)`, with the old series used only before the new one starts. Monthly
  inflation is `CPI_t / CPI_{t−1} − 1`. Each splice must not create a monthly jump larger than the series'
  99th-percentile monthly change.
- **Table.** `data/planner/monthly_returns.csv` (`month, r_equity, r_debt, infl`) keeps only months where all three
  exist. See `docs/DECISIONS.md` for the current range.

## 2. Stationary bootstrap

Politis & Romano (1994). Whole **rows** (equity, debt and inflation of the same month) are resampled together, so their
joint behaviour is kept. Each path starts at a uniform random row. At each later month, with probability `1/b` it jumps
to a new uniform random row; otherwise it takes the next row, wrapping round. `b` is the largest stationary-bootstrap
estimate across the three columns from `arch.bootstrap.optimal_block_length` (Politis & White 2004, Patton, Politis
& White 2009 correction), rounded and clamped to [3, 24] months. It is computed once and stored in `meta.json`. 10,000
paths with a seeded NumPy generator: the same seed gives the same answer.

## 3. Monthly simulation

For month `t = 0 … T−1`, contributions are made at the start of each month:

```
SIP_t = SIP_1 × (1 + step_up)^floor(t/12)
E += w_e × SIP_t ;  D += w_d × SIP_t ;  cost bases likewise
E ×= 1 + r_e ;  D ×= 1 + r_d ;  deflator ×= 1 + infl
every 12th month: rebalance E, D to the target weights
```

- **Rebalancing** trades are not taxed. The selling side keeps a proportional share of its cost basis and the buying
  side adds the amount at cost, so the final cost basis is approximate.
- **Cautious future:** every sampled equity return is lowered by `ln(1.02)/12` in log terms, about 2 percentage
  points a year.
- **Tax** (illustrative; one redemption in the goal year; rules as of 1 Feb 2026):
  - equity: 12.5% on long-term gains above ₹1.25 lakh (Finance Act 2024; unchanged in Budget 2026),
    `0.125 × max(0, gain_E − 1,25,000)`;
  - debt funds bought on or after 1 April 2023: gains taxed at the investor's slab rate,
    `slab × max(0, gain_D)`.

  Confirm with a tax professional.
- **Real final value** = `(E + D − tax) / deflator`, in today's rupees. The success probability is the share of paths
  with real final value ≥ goal. The fan chart shows the 10/25/50/75/90th percentiles of the after-tax-if-redeemed real
  value at each year-end.
- **Fixed-rate comparison:** the same plan at a constant 12% a year nominal with 6% inflation and no tax, labelled
  "What a typical fixed-rate calculator would say".

## 4. Goal solver and bad-timing test

- **Solver:** bisection on the first-month SIP in `[0, goal]`. Every iteration reuses the **same** sampled paths
  (common random numbers), so the answer is stable. It stops within 0.5 percentage points of the target, or after 20
  iterations. If even a SIP equal to the goal fails, it reports "not reachable".
- **Bad timing:** the worst 24-month window of cumulative equity return in the table (all three columns) replaces the
  last 24 months of every path. The page reports the success probability under this stress.

## 5. Calibration

For every start month with 120 months of data after it, a real ₹10,000-a-month SIP (70/30, rebalanced yearly, same tax
rules) is run through what actually happened. Its real final value per rupee invested is then compared with the
simulator's 10–90% range for the same plan. About 80% of real outcomes should fall inside. The overlapping windows
share most of their months, so they are not independent, and the sample is small.

## 6. Monitor

For each watched stock with at least 120 trading days of history (up to 250 are used):

1. **Market model** (MacKinlay 1997): OLS of the daily return on the NIFTY 50 return over the window ending yesterday,
   giving α and β. Abnormal return `AR_t = r_t − (α + β r_m,t)`.
2. **EWMA volatility** (RiskMetrics, λ = 0.94) of the residuals: `σ²_t = λσ²_{t−1} + (1−λ)ε²_{t−1}`, seeded with the
   sample variance of the first 30 residuals. Today's σ is the one-step-ahead forecast.
3. **Score** `z = AR/σ`, with a two-sided p-value from the standard normal.
4. **Benjamini–Hochberg** (1995) at q = 0.10 across all of the day's tests on the watchlist.
5. **Alert** only if BH-significant **and** |AR| ≥ 1.5%.
6. **Volume:** modified z-score (Iglewicz & Hoaglin 1993) against the previous 60 days, `M = 0.6745 (v − median)/MAD`,
   flagged at M ≥ 3.5 (no BH needed).
7. **Funds:** daily NAV change divided by the fund's own EWMA volatility, flagged at |z| ≥ 3.

**Explanations:** NSE announcements and news clusters about the symbol published in the 24 hours before the 15:30 IST
close, most recent first, at most 3.

## 7. News

- **Normalise:** lower case, strip the source suffix (" - Publisher") and punctuation.
- **Entities:** whole-word, case-insensitive alias matching. The longest alias wins where matches overlap. Aliases
  shorter than 3 characters count only as the exact upper-case NSE symbol (e.g. "LT").
- **SimHash** (Charikar 2002; Manku et al. 2007): a 64-bit fingerprint over word 3-shingles (hash = first 8 bytes of
  BLAKE2b). Two headlines are the same story at Hamming distance ≤ 3 within 72 hours, grouped by union-find. The
  earliest headline represents the cluster. With these settings, one-word rewrites are usually *not* merged
  (`DECISIONS.md`).
- **Tone:** `tahp0604/finbert-sentfin` (FinBERT fine-tuned on SEntFiN 1.0) is run on each cluster's representative,
  max 64 tokens, batch 32, on CPU. It stores `label, p_pos, p_neg, p_neu` and `score = p_pos − p_neg`. Baseline:
  Loughran & McDonald (2011) word lists, `(pos − neg)/(pos + neg + 1)`. **Tone describes the headline; it is not a
  forecast.**

### Sentiment evaluation

Computed by `python -m lakshya.jobs.evaluate_sentiment --write-methods`. No number below was copied from anywhere.

<!-- sentiment-eval:begin -->
Not yet evaluated. (a) SEntFiN 1.0's licence could not be verified, so its test split was not downloaded. (b) The
owner-labelled file `data/raw/labelled_headlines.csv` is an empty template.
<!-- sentiment-eval:end -->

## 8. Insights lab (event study)

- **Events:** one per (symbol, trading day, group). Groups are headline clusters with |score| ≥ 0.5 (positive or
  negative) and NSE announcements by feed type. Day 0 is the first trading day whose close comes after publication.
- Market model on trading days [−250, −30]; abnormal returns over [−10, +5].
- **CAR** over [0, +1] and [−1, +5]; the cross-sectional mean per group; a t-test; a **permutation test** (2,000 sets of
  random non-event days per symbol; two-sided); and a **placebo** CAR over [−10, −2], which should be about zero.
- Conclusions appear only once a group has ≥ 50 events; until then the page shows "Collecting data: N of 50 events".

## 9. Goal + market link (local mode)

With holdings and goals in `~/.lakshya/config.toml`, the daily job values each goal's holdings at the latest NAVs and
closes and re-runs the planner with that corpus. It reports the change in success probability since the last record
of the previous month and, if it fell, the SIP that would restore the earlier level (solver above).

## References

Politis & Romano (1994), JASA 89(428). Politis & White (2004), Econometric Reviews 23(1); Patton, Politis & White
(2009). MacKinlay (1997), JEL 35(1). J.P. Morgan/Reuters (1996) RiskMetrics Technical Document. Benjamini & Hochberg
(1995), JRSS-B 57. Charikar (2002). Manku, Jain & Das Sarma (2007). Iglewicz & Hoaglin (1993). Loughran & McDonald
(2011). Araci (2019) FinBERT. Sinha et al. (2022) SEntFiN 1.0, JASIST 73(9). Tetlock (2007), JF 62.
