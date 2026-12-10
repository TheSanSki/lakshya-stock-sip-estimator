"""Daily stock prices behind a swappable provider interface (section 5.4)."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Protocol

import pandas as pd

from lakshya.store import PRICE_COLUMNS

log = logging.getLogger(__name__)


class PriceProvider(Protocol):
    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        """Columns: date, symbol, open, high, low, close, adj_close, volume."""
        ...


def to_yahoo(symbol: str) -> str:
    return symbol if symbol.startswith("^") or "." in symbol else f"{symbol}.NS"


def from_yahoo(ticker: str) -> str:
    return ticker[:-3] if ticker.endswith(".NS") else ticker


class YFinanceProvider:
    """Yahoo Finance via yfinance (unofficial; personal and educational use). One batched download per call."""

    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        import yfinance as yf

        tickers = [to_yahoo(s) for s in symbols]
        raw = yf.download(
            tickers,
            start=start.isoformat(),
            end=(end + timedelta(days=1)).isoformat(),
            auto_adjust=False,
            actions=False,
            group_by="ticker",
            progress=False,
            threads=False,
        )
        if raw is None or raw.empty:
            raise RuntimeError("yfinance returned no data")
        frames = []
        for t in tickers:
            if t not in raw.columns.get_level_values(0):
                log.warning("no prices for %s", t)
                continue
            part = raw[t].dropna(how="all").reset_index()
            part.columns = [str(c).lower().replace(" ", "_") for c in part.columns]
            part = part.rename(columns={"adj_close": "adj_close"})
            part["symbol"] = from_yahoo(t)
            frames.append(part)
        if not frames:
            raise RuntimeError("yfinance returned no usable tickers")
        df = pd.concat(frames, ignore_index=True)
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        return df.dropna(subset=["close"])[PRICE_COLUMNS]


class CSVProvider:
    """Reads recorded bars from a CSV (tests and offline runs)."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        df = pd.read_csv(self.path, dtype={"date": str, "symbol": str})
        mask = df["symbol"].isin(symbols) & (df["date"] >= start.isoformat()) & (df["date"] <= end.isoformat())
        return df.loc[mask, PRICE_COLUMNS].reset_index(drop=True)
