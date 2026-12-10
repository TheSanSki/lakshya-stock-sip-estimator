"""Goal + market link, local mode only (section 6.12).

``~/.lakshya/config.toml`` may hold goals and the holdings set aside for each::

    [[goals]]
    name = "Child's education"
    goal_today = 5000000        # in today's rupees
    goal_year = 2038
    sip_month1 = 15000
    step_up = 0.10
    w_equity = 0.7
    slab_rate = 0.30
    holdings = [
      { scheme_code = "100822", units = 1234.5 },
      { symbol = "INFY", quantity = 10 },
    ]

The digest re-runs the planner with today's corpus, shows the change in success probability since the last month-end
and the SIP that would restore that level. Data stays in ~/.lakshya.
"""

from __future__ import annotations

from datetime import date

from lakshya import store
from lakshya.config import Settings, load_local_config
from lakshya.planner.data import load_planner_data
from lakshya.planner.simulate import Plan, sample_indices, simulate
from lakshya.planner.solver import required_sip


def corpus_value(holdings: list[dict], navs: dict[str, float], closes: dict[str, float]) -> tuple[float, list[str]]:
    total, missing = 0.0, []
    for h in holdings:
        if "scheme_code" in h:
            nav = navs.get(str(h["scheme_code"]))
            if nav is None:
                missing.append(str(h["scheme_code"]))
                continue
            total += nav * float(h["units"])
        elif "symbol" in h:
            px = closes.get(h["symbol"].upper())
            if px is None:
                missing.append(h["symbol"])
                continue
            total += px * float(h["quantity"])
    return total, missing


def previous_month_end(history: list[dict], name: str, today: date) -> dict | None:
    """Latest record for ``name`` dated before the current month."""
    this_month = today.strftime("%Y-%m")
    older = [h for h in history if h["name"] == name and h["date"][:7] < this_month]
    return max(older, key=lambda h: h["date"]) if older else None


def update_goal_link(settings: Settings, today: date | None = None) -> str:
    today = today or date.today()
    cfg = load_local_config(settings)
    goals = cfg.get("goals", [])
    if not goals:
        return "no goals configured"
    data = load_planner_data(str(settings.planner_dir))
    funds = store.read_json(settings.store_dir / "funds" / "latest.json", default=[]) or []
    navs = {f["scheme_code"]: f["nav"] for f in funds if "nav" in f}
    prices = store.read_prices(settings.store_dir)
    closes = {}
    if not prices.empty:
        last = prices.sort_values("date").groupby("symbol").last()
        closes = last["close"].to_dict()

    hist_path = settings.store_dir / "goals" / "history.jsonl"
    history = store.read_jsonl(hist_path)
    results = []
    for g in goals:
        corpus, missing = corpus_value(g.get("holdings", []), navs, closes)
        years = max(1, int(g["goal_year"]) - today.year)
        plan = Plan(
            goal_today=float(g["goal_today"]),
            years=min(30, years),
            sip_month1=float(g.get("sip_month1", 0)),
            step_up=float(g.get("step_up", 0)),
            w_equity=float(g.get("w_equity", 0.7)),
            current_corpus=corpus,
            slab_rate=float(g.get("slab_rate", 0.30)),
            n_paths=5000,
        )
        idx = sample_indices(len(data.table), plan, data.block_length)
        prob = float((simulate(data.table, idx, plan).real_final >= plan.goal_today).mean())
        prev = previous_month_end(history, g["name"], today)
        res = {
            "name": g["name"],
            "date": today.isoformat(),
            "corpus": round(corpus, 2),
            "probability": prob,
            "missing_prices": missing,
        }
        if prev:
            res["previous_probability"] = prev["probability"]
            res["previous_date"] = prev["date"]
            if prob < prev["probability"]:
                solved = required_sip(
                    data.table, plan, data.block_length, target_prob=max(0.5, min(0.99, prev["probability"]))
                )
                res["restore_sip"] = solved["sip_month1"]
        results.append(res)
        history = store.merge_records(
            history,
            [
                {
                    "id": f"{g['name']}|{today.isoformat()}",
                    "name": g["name"],
                    "date": today.isoformat(),
                    "probability": prob,
                }
            ],
        )
    store.write_jsonl(hist_path, history)
    store.write_json(
        settings.store_dir / "goals" / "latest.json",
        {"goals": results, "label": "Based on past data. Not a prediction or a guarantee."},
    )
    return f"{len(results)} goals updated"
