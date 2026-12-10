"""Month-end NAVs and monthly simple returns (section 5.1 / 6.1)."""

from __future__ import annotations

from datetime import date

import pandas as pd

OUTLIER_THRESHOLD = 0.40


def month_end_nav(navs: pd.DataFrame, as_of: date | None = None) -> pd.Series:
    """Last available NAV in each calendar month, indexed by monthly Period.

    The first month is dropped as partial. The month containing ``as_of`` (if given) is dropped as incomplete.
    """
    df = navs.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")
    month = df["date"].dt.to_period("M")
    s = df.groupby(month)["nav"].last()
    s = s.iloc[1:]
    if as_of is not None:
        s = s[s.index < pd.Period(as_of, freq="M")]
    return s


def monthly_returns(month_end: pd.Series) -> pd.Series:
    """r_t = NAV_t / NAV_{t-1} - 1. Requires consecutive months; gaps raise."""
    idx = month_end.index
    if len(idx) > 1:
        expected = pd.period_range(idx.min(), idx.max(), freq="M")
        if len(expected) != len(idx):
            missing = expected.difference(idx)
            raise ValueError(f"missing month-end NAVs: {[str(m) for m in missing[:5]]}")
    return (month_end / month_end.shift(1) - 1).dropna()


def flag_outliers(returns: pd.Series, threshold: float = OUTLIER_THRESHOLD) -> list[str]:
    """Months with |return| > threshold, for manual review (likely data error or merger)."""
    return [str(m) for m in returns.index[returns.abs() > threshold]]
