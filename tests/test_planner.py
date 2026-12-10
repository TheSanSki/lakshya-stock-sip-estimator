"""Planner formulas against hand-checked answers (sections 6.1-6.7). All data is synthetic."""

from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from lakshya.ingest.cpi import ChainLinkError, chain_link, splice_jump_ok
from lakshya.ingest.mf import ShapeError, parse_scheme
from lakshya.planner.bootstrap import stationary_indices
from lakshya.planner.calibrate import calibration
from lakshya.planner.returns import flag_outliers, month_end_nav, monthly_returns
from lakshya.planner.simulate import Plan, run_plan, simulate, sip_schedule, stress_indices, worst_window
from lakshya.planner.solver import required_sip
from lakshya.planner.tax import debt_tax, equity_tax
from lakshya.planner.xirr import xirr

# ---------- XIRR ----------


def test_xirr_one_year_ten_percent():
    assert xirr([(date(2020, 1, 1), -1000), (date(2020, 12, 31), 1100)]) == pytest.approx(0.1, abs=1e-9)


def test_xirr_known_example():
    # Two deposits of 1000 a year apart, 2200 back after two years (365-day years).
    # Hand check: 1000(1+r)^2 + 1000(1+r) = 2200 -> r^2 + 3r - 0.2 = 0 -> r = (-3 + sqrt(9.8)) / 2
    flows = [(date(2021, 1, 1), -1000), (date(2022, 1, 1), -1000), (date(2023, 1, 1), 2200)]
    assert xirr(flows) == pytest.approx((-3 + 9.8**0.5) / 2, abs=1e-8)


def test_xirr_negative_return():
    assert xirr([(date(2020, 1, 1), -1000), (date(2020, 12, 31), 500)]) == pytest.approx(-0.5, abs=1e-9)


def test_xirr_single_sign_raises():
    with pytest.raises(ValueError):
        xirr([(date(2020, 1, 1), -1000), (date(2021, 1, 1), -10)])


# ---------- returns ----------


def test_month_end_and_returns():
    navs = pd.DataFrame(
        {
            "date": pd.to_datetime(
                ["2020-01-15", "2020-01-31", "2020-02-10", "2020-02-28", "2020-03-31", "2020-04-15"]
            ),
            "nav": [9.0, 10.0, 10.5, 11.0, 12.1, 12.5],
        }
    )
    me = month_end_nav(navs, as_of=date(2020, 4, 20))
    assert [str(m) for m in me.index] == ["2020-02", "2020-03"]  # first month partial, April incomplete
    r = monthly_returns(me)
    assert r.iloc[0] == pytest.approx(0.1)


def test_outlier_flag():
    r = pd.Series([0.01, 0.5, -0.45], index=pd.period_range("2020-01", periods=3, freq="M"))
    assert flag_outliers(r) == ["2020-02", "2020-03"]


def test_mfapi_shape_checked():
    meta, df = parse_scheme({"meta": {"scheme_name": "X"}, "data": [{"date": "02-01-2020", "nav": "10.5"}]})
    assert df.iloc[0]["nav"] == 10.5
    with pytest.raises(ShapeError):
        parse_scheme({"data": []})
    with pytest.raises(ShapeError):
        parse_scheme({"meta": {}, "data": [{"d": 1}]})


# ---------- SIP simulator ----------


def _const_table(r_e=0.01, r_d=0.01, infl=0.0):
    return np.array([[r_e, r_d, infl]])


def test_constant_return_matches_annuity_due():
    months, r, sip = 120, 0.01, 1000.0
    plan = Plan(goal_today=1, years=10, sip_month1=sip, w_equity=0.6, slab_rate=0.0, n_paths=1)
    idx = np.zeros((1, months), dtype=np.int32)
    res = simulate(_const_table(r, r, 0.0), idx, plan)
    fv_due = sip * ((1 + r) ** months - 1) / r * (1 + r)
    gross = res.final_E[0] + res.final_D[0]
    assert gross == pytest.approx(fv_due, rel=1e-12)
    # tax: equity gain above 1.25 lakh at 12.5%, debt at slab 0
    gain_E = res.final_E[0] - 0.6 * 120 * sip  # weights equal growth, so rebalancing moves nothing
    assert res.real_final[0] == pytest.approx(gross - 0.125 * max(0, gain_E - 125_000), rel=1e-9)


def test_step_up_once_per_year():
    s = sip_schedule(100, 0.10, 36)
    assert np.allclose(s[:12], 100) and np.allclose(s[12:24], 110) and np.allclose(s[24:], 121)


def test_rebalancing_restores_weights():
    table = np.array([[0.05, 0.0, 0.0]])  # equity grows, debt doesn't -> drift
    plan = Plan(goal_today=1, years=1, sip_month1=1000, w_equity=0.7, n_paths=1)
    res = simulate(table, np.zeros((1, 12), dtype=np.int32), plan)
    assert res.final_E[0] / (res.final_E[0] + res.final_D[0]) == pytest.approx(0.7)
    no_reb = simulate(table, np.zeros((1, 12), dtype=np.int32), plan, rebalance=False)
    assert no_reb.final_E[0] / (no_reb.final_E[0] + no_reb.final_D[0]) > 0.75


def test_inflation_deflates():
    plan = Plan(goal_today=1, years=1, sip_month1=0, current_corpus=1000, slab_rate=0, n_paths=1)
    res = simulate(np.array([[0.0, 0.0, 0.01]]), np.zeros((1, 12), dtype=np.int32), plan)
    assert res.real_final[0] == pytest.approx(1000 / 1.01**12)


def test_cautious_lowers_equity_by_about_two_points():
    plan = Plan(
        goal_today=1, years=1, sip_month1=0, current_corpus=100, w_equity=1.0, slab_rate=0, cautious=True, n_paths=1
    )
    res = simulate(np.array([[0.0, 0.0, 0.0]]), np.zeros((1, 12), dtype=np.int32), plan)
    assert res.final_E[0] == pytest.approx(100 / 1.02)


# ---------- tax ----------


def test_tax_rules():
    assert equity_tax(125_000) == 0
    assert equity_tax(100_000) == 0
    assert equity_tax(250_000) == pytest.approx(0.125 * 125_000)
    assert debt_tax(-5) == 0
    assert debt_tax(1000, 0.3) == pytest.approx(300)


# ---------- bootstrap ----------


def test_bootstrap_reproducible_and_real_rows():
    a = stationary_indices(50, 200, 60, 6, np.random.default_rng(1))
    b = stationary_indices(50, 200, 60, 6, np.random.default_rng(1))
    assert np.array_equal(a, b)
    assert a.min() >= 0 and a.max() < 50


def test_bootstrap_mean_run_length():
    b = 8
    n = 10_000  # large table so accidental "next row" jumps are rare
    idx = stationary_indices(n, 2000, 240, b, np.random.default_rng(3))
    breaks = np.diff(idx, axis=1) != 1
    breaks &= ~((idx[:, :-1] == n - 1) & (idx[:, 1:] == 0))
    runs = idx.size / (breaks.sum() + idx.shape[0])
    assert runs == pytest.approx(b, rel=0.10)


# ---------- CPI chain-link ----------


def _series(start, values):
    return pd.Series(values, index=pd.period_range(start, periods=len(values), freq="M"), dtype=float)


def test_chain_link_scales_old_series():
    old = _series("2010-01", [50, 51, 52, 53, 54, 55])  # base A
    new = _series("2010-04", [106, 108, 110, 112])  # base B = 2x A over the overlap
    combined, factor = chain_link(old, new)
    assert factor == pytest.approx(2.0)
    assert combined.loc[pd.Period("2010-01", "M")] == pytest.approx(100)
    assert combined.loc[pd.Period("2010-05", "M")] == 108  # new series used from its start
    assert splice_jump_ok(combined, pd.Period("2010-04", "M"))


def test_chain_link_no_overlap_needs_factor():
    old, new = _series("2010-01", [50, 51]), _series("2010-03", [104, 106])
    with pytest.raises(ChainLinkError):
        chain_link(old, new)
    combined, _ = chain_link(old, new, linking_factor=2.0)
    assert combined.iloc[1] == 102


def test_splice_jump_detected():
    s = _series("2010-01", [100 * 1.005**i for i in range(24)])
    s.iloc[12:] *= 1.2
    assert not splice_jump_ok(s, pd.Period("2011-01", "M"))


# ---------- synthetic history for the solver / stress / calibration ----------


@pytest.fixture
def synthetic_table():
    rng = np.random.default_rng(0)
    n = 240
    return np.column_stack([rng.normal(0.01, 0.05, n), rng.normal(0.006, 0.003, n), rng.normal(0.005, 0.004, n)])


def test_solver_hits_target(synthetic_table):
    plan = Plan(goal_today=2_000_000, years=10, sip_month1=0, n_paths=2000, seed=5)
    out = required_sip(synthetic_table, plan, 6, target_prob=0.8)
    assert out["reachable"]
    check = run_plan(synthetic_table, replace(plan, sip_month1=out["sip_month1"]), 6)
    assert check["probability"] == pytest.approx(0.8, abs=0.01)


def test_solver_not_reachable():
    table = np.array([[-0.7, -0.7, 0.01]] * 30)  # everything loses money
    plan = Plan(goal_today=1_000_000, years=5, sip_month1=0, n_paths=200)
    assert required_sip(table, plan, 5)["reachable"] is False


def test_worst_window_and_stress(synthetic_table):
    t = synthetic_table.copy()
    t[100:124, 0] = -0.2
    start, cum = worst_window(t)
    assert start == 100 and cum == pytest.approx(0.8**24 - 1)
    idx = np.zeros((3, 60), dtype=np.int32)
    s_idx, *_ = stress_indices(idx, t)
    assert np.array_equal(s_idx[0, -24:], np.arange(100, 124))


def test_run_plan_outputs(synthetic_table):
    out = run_plan(synthetic_table, Plan(goal_today=1_000_000, years=5, sip_month1=15_000, n_paths=500), 6)
    assert 0 <= out["probability"] <= 1
    assert len(out["percentiles"]["p50"]) == 5
    p = out["percentiles"]
    assert all(a <= b for a, b in zip(p["p10"], p["p90"], strict=True))
    assert len(out["fixed_rate"]["values"]) == 5


def test_calibration_shape(synthetic_table):
    months = [str(m) for m in pd.period_range("2000-01", periods=len(synthetic_table), freq="M")]
    cal = calibration(synthetic_table, months, 6, n_paths=1000)
    assert cal["available"] and cal["n_windows"] == 121
    assert 0 <= cal["share_inside_band"] <= 1
    assert sum(cal["histogram"]["real_counts"]) == 121


def test_load_chain_from_files(tmp_path):
    from lakshya.ingest.cpi import load_chain

    (tmp_path / "a.csv").write_text("month,index\n2010-01,50\n2010-02,50.5\n2010-03,51\n2010-04,51.5\n")
    (tmp_path / "b.csv").write_text("month,index\n2010-03,102\n2010-04,103\n2010-05,104\n")
    (tmp_path / "series.toml").write_text(
        '[[series]]\nname = "OLD"\nfile = "a.csv"\n\n[[series]]\nname = "NEW"\nfile = "b.csv"\n'
    )
    df, links = load_chain(tmp_path)
    assert df["month"].tolist() == ["2010-01", "2010-02", "2010-03", "2010-04", "2010-05"]
    assert df["source_series"].tolist() == ["OLD", "OLD", "NEW", "NEW", "NEW"]
    assert df["index"].iloc[0] == pytest.approx(100)
    assert links[0]["factor"] == pytest.approx(2.0)
