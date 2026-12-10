"""Monitor formulas (section 6.8) on synthetic data and hand-checked examples."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from lakshya.ingest.announcements import parse_feed, parse_nse_time, symbol_from_link
from lakshya.monitor import digest as dg
from lakshya.monitor.ewma import ewma_variance
from lakshya.monitor.fdr import benjamini_hochberg
from lakshya.monitor.market_model import abnormal, fit
from lakshya.monitor.scores import modified_z, score_fund, score_stock, two_sided_p

FIX = Path(__file__).parent / "fixtures" / "daily"


def test_market_model_recovers_alpha_beta():
    rng = np.random.default_rng(0)
    m = rng.normal(0, 0.01, 5000)
    s = 0.0005 + 1.3 * m + rng.normal(0, 0.002, 5000)
    a, b = fit(s, m)
    assert a == pytest.approx(0.0005, abs=1e-4) and b == pytest.approx(1.3, abs=0.01)
    assert abnormal([0.02], [0.01], a, b)[0] == pytest.approx(0.02 - a - b * 0.01)


def test_ewma_hand_computed():
    s2 = ewma_variance(np.array([1.0, -1.0, 2.0]), lam=0.94, seed_n=2)
    assert s2 == pytest.approx([2.0, 1.94, 1.8836, 2.010584])


def test_bh_textbook_example():
    # Benjamini & Hochberg (1995), section 4: 15 p-values, q = 0.05 -> the 4 smallest are rejected.
    p = [
        0.0001,
        0.0004,
        0.0019,
        0.0095,
        0.0201,
        0.0278,
        0.0298,
        0.0344,
        0.0459,
        0.3240,
        0.4262,
        0.5719,
        0.6528,
        0.7590,
        1.0,
    ]
    assert benjamini_hochberg(p, q=0.05).sum() == 4
    assert benjamini_hochberg(p, q=0.05)[:4].all()


def test_bh_false_alarms_on_noise():
    rng = np.random.default_rng(1)
    trials, m, q = 4000, 15, 0.10
    any_alarm = sum(benjamini_hochberg(rng.uniform(size=m), q).any() for _ in range(trials))
    # Under the global null, FDR = P(any rejection) <= q.
    assert any_alarm / trials <= q + 0.015


def test_modified_z_hand_example():
    assert modified_z(10, [1, 2, 3, 4, 100]) == pytest.approx(0.6745 * 7)
    assert modified_z(5, [3, 3, 3]) is None


def test_two_sided_p():
    assert two_sided_p(1.959964) == pytest.approx(0.05, abs=1e-6)


def test_score_stock_detects_planted_shock():
    rng = np.random.default_rng(3)
    m = rng.normal(0, 0.01, 251)
    s = 1.0 * m + rng.normal(0, 0.01, 251)
    s[-1] = m[-1] + 0.05  # 5 sigma
    sc = score_stock(s, m)
    assert sc["z"] > 4 and sc["p"] < 1e-4
    assert score_stock(s[:100], m[:100]) is None  # under 120 days of history


def test_detector_on_synthetic_watchlist():
    prices = pd.read_csv(FIX / "prices.csv", dtype={"date": str})
    tested = dg.detect_stocks(prices, ["SYNTHA", "SYNTHB", "SYNTHC", "SYNTHD"], "^SYNIDX")
    by = {t["symbol"]: t for t in tested}
    assert by["SYNTHA"]["move_alert"] and by["SYNTHA"]["bh_pass"]
    assert not by["SYNTHC"]["move_alert"]
    assert by["SYNTHB"]["volume_flag"]
    recs = dg.alert_records(tested)
    assert {r["symbol"] for r in recs} >= {"SYNTHA", "SYNTHB"}
    assert set(recs[0]) >= {
        "date",
        "symbol",
        "r",
        "r_market",
        "beta",
        "AR",
        "sigma",
        "z",
        "p",
        "bh_pass",
        "volume_M",
        "explanations",
    }


def test_detector_false_alarm_rate_on_noise():
    rng = np.random.default_rng(9)
    alarms, days = 0, 40
    for _ in range(days):
        m = rng.normal(0, 0.01, 260)
        rows = []
        dates = pd.bdate_range("2024-01-01", periods=260).strftime("%Y-%m-%d")
        px_m = 100 * np.cumprod(1 + m)
        rows += [(d, "^IDX", p, p) for d, p in zip(dates, px_m, strict=True)]
        for k in range(12):
            r = m + rng.normal(0, 0.015, 260)
            px = 100 * np.cumprod(1 + r)
            rows += [(d, f"S{k}", p, p) for d, p in zip(dates, px, strict=True)]
        df = pd.DataFrame(rows, columns=["date", "symbol", "close", "adj_close"])
        df["volume"] = np.nan
        alarms += any(t["move_alert"] for t in dg.detect_stocks(df, [f"S{k}" for k in range(12)], "^IDX"))
    assert alarms / days <= 0.2


def test_fund_score():
    rng = np.random.default_rng(4)
    r = rng.normal(0, 0.005, 200)
    r[-1] = 0.03
    sc = score_fund(r)
    assert sc["flag"] and sc["z"] > 3


def test_explanations_window():
    anns = [
        {
            "symbol": "X",
            "title": "in window",
            "link": "https://e.invalid/a",
            "published_at": "2026-12-10T10:00:00+05:30",
        },
        {"symbol": "X", "title": "too old", "link": "https://e.invalid/b", "published_at": "2026-12-09T15:00:00+05:30"},
        {
            "symbol": "X",
            "title": "after close",
            "link": "https://e.invalid/c",
            "published_at": "2026-12-10T16:00:00+05:30",
        },
        {"symbol": "Y", "title": "other", "link": "https://e.invalid/d", "published_at": "2026-12-10T11:00:00+05:30"},
    ]
    news = [
        {
            "id": "n1",
            "cluster_id": "n1",
            "symbols": ["X"],
            "title": "news",
            "link": "https://e.invalid/n",
            "published_at": "2026-12-10T12:00:00+05:30",
        }
    ]
    ex = dg.explanations("X", "2026-12-10", anns, news)
    assert [e["title"] for e in ex] == ["news", "in window"]


def test_parse_nse_feed():
    recs = parse_feed((FIX / "feeds" / "Online_announcements.xml").read_bytes(), "announcements")
    assert len(recs) == 3
    a = recs[0]
    assert a["symbol"] == "SYNTHA" and a["published_at"] == "2026-12-10T10:15:00+05:30"
    assert a["title"].startswith("Synthetic Alpha Limited:")
    assert symbol_from_link("https://x/corporate/M&M_10122026_x.pdf") == "M&M"
    assert parse_nse_time("bad") is None
