"""Event study (section 6.11) and goal link (6.12) on synthetic data."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from lakshya.lab import event_study as es
from lakshya.lab.goal_link import corpus_value, previous_month_end


def _series(n=700, n_sym=6, seed=0):
    rng = np.random.default_rng(seed)
    dates = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2023-01-02", periods=n)]
    rm = rng.normal(0, 0.01, n)
    out = {}
    for k in range(n_sym):
        r = 0.0002 + 1.0 * rm + rng.normal(0, 0.01, n)
        out[f"S{k}"] = es.SymbolSeries(dates, r, rm)
    return out


def _events(series, rng, per_symbol=12, effect=0.0):
    evs = []
    for sym, s in series.items():
        days = rng.choice(np.arange(260, len(s.r) - 10), per_symbol, replace=False)
        for t0 in days:
            s.r[t0] += effect
            evs.append({"symbol": sym, "published_at": f"{s.dates[t0]}T09:00:00+05:30", "group": "positive headline"})
    return evs


def test_planted_effect_is_detected():
    series = _series()
    evs = _events(series, np.random.default_rng(1), effect=0.02)
    g = es.study(evs, series)["groups"][0]
    assert g["n"] == 72 and g["enough"]
    assert g["car_0_1"] == pytest.approx(0.02, abs=0.006)
    assert g["permutation_p"] < 0.01 and g["p_t_0_1"] < 0.01
    assert abs(g["placebo_car"]) < 0.01
    assert "higher" in g["sentence"]
    assert len(g["curve"]["mean"]) == 7


def test_random_dates_show_no_effect():
    series = _series(seed=5)
    evs = _events(series, np.random.default_rng(2), effect=0.0)
    g = es.study(evs, series)["groups"][0]
    assert abs(g["car_0_1"]) < 0.006
    assert g["permutation_p"] > 0.05
    assert abs(g["placebo_car"]) < 0.01


def test_small_sample_withholds_conclusion():
    series = _series(n_sym=2)
    evs = _events(series, np.random.default_rng(3), per_symbol=5, effect=0.05)
    g = es.study(evs, series)["groups"][0]
    assert not g["enough"] and g["sentence"] == "Collecting data: 10 of 50 events."


def test_day0_is_first_close_after_publication():
    s = es.SymbolSeries(["2026-12-08", "2026-12-09", "2026-12-10"], np.zeros(3), np.zeros(3))
    assert es.day0_index(s, "2026-12-08T15:00:00+05:30") == 0
    assert es.day0_index(s, "2026-12-08T16:00:00+05:30") == 1  # after the close -> next trading day
    assert es.day0_index(s, "2026-12-10T18:00:00+05:30") is None


def test_events_from_records():
    news = [
        {"id": "a", "cluster_id": "a", "score": 0.8, "symbols": ["X"], "published_at": "2026-01-01T10:00:00+05:30"},
        {"id": "b", "cluster_id": "a", "score": 0.9, "symbols": ["X"], "published_at": "2026-01-01T11:00:00+05:30"},
        {"id": "c", "cluster_id": "c", "score": 0.2, "symbols": ["X"], "published_at": "2026-01-01T12:00:00+05:30"},
        {
            "id": "d",
            "cluster_id": "d",
            "score": -0.7,
            "symbols": ["Y", "Z"],
            "published_at": "2026-01-01T12:00:00+05:30",
        },
    ]
    anns = [{"symbol": "X", "feed": "financial_results", "published_at": "2026-01-01T09:00:00+05:30"}]
    ev = es.events_from_records(news, anns, {"X", "Y"})
    assert sorted(e["group"] for e in ev) == ["NSE: financial_results", "negative headline", "positive headline"]


def test_goal_corpus_and_previous_month():
    total, missing = corpus_value(
        [{"scheme_code": "1", "units": 10}, {"symbol": "abc", "quantity": 2}, {"symbol": "ZZZ", "quantity": 1}],
        {"1": 50.0},
        {"ABC": 100.0},
    )
    assert total == 700.0 and missing == ["ZZZ"]
    hist = [
        {"name": "g", "date": "2026-11-28", "probability": 0.7},
        {"name": "g", "date": "2026-11-30", "probability": 0.72},
        {"name": "g", "date": "2026-12-05", "probability": 0.6},
    ]
    assert previous_month_end(hist, "g", date(2026, 12, 10))["probability"] == 0.72
