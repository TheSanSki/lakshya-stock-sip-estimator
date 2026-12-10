# Test fixtures

Everything under this folder is **synthetic**: made-up companies (Synthetic Alpha, SYNTHA, …), a made-up index
(`^SYNIDX`), generated prices, hand-written RSS documents in the shape of NSE / publisher / Google News feeds, a
made-up fund (scheme 900001) and a six-word stand-in for the Loughran–McDonald dictionary. None of it is real market
data and none of it is shown in the app. `make_daily_fixtures.py` regenerates `daily/prices.csv` and `daily/mf/`.
