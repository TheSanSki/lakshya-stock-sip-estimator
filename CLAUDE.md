# CLAUDE.md — Lakshya

Open-source goal/SIP planner and watchlist monitor for Indian investors.

**The full brief is `BUILD_SPEC.md`. Read it completely before doing anything, and follow its phases in order.**

Rules that always apply:
- Python 3.12 server-side; plain HTML/CSS/vanilla JS pages; no frameworks or bundlers.
- Never invent data, scheme codes, statistics or citations. Tests use synthetic fixtures; real data comes only from the
  sources in BUILD_SPEC section 5, or the owner downloads it manually.
- No price prediction, no buy/sell language, no product recommendations (BUILD_SPEC section 3).
- Never scrape nseindia.com pages; use its official RSS feeds only. Google News RSS only in local mode.
- The Render web app is read-only and must not depend on torch/transformers.
- Run `pytest -q` and `ruff check` before each commit. Don't push.
