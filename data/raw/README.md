# data/raw

Manually downloaded or fetched source files. Only `manifest.json`, this README and the labelling template are
tracked in git; everything else here is ignored. See `docs/DATA.md` for what goes where.

## labelled_headlines.csv (for the sentiment evaluation)

Label 200 **recent, real** headlines about watched stocks by hand, one per row:

- `title`: the headline exactly as published (copy from the digest's "Headlines" list or `data/store/news/*.jsonl`).
- `label`: `positive`, `negative` or `neutral` — the **tone of the headline for the company named**, not what you
  think the stock will do. When unsure, use `neutral`.

Label before looking at the model's tag. Then run `python -m lakshya.jobs.evaluate_sentiment`.
