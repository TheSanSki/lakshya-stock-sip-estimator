from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
BASE = {"goal_today": 5_000_000, "years": 12, "sip_month1": 15_000, "step_up": 0.1, "w_equity": 0.7, "n_paths": 500}


def test_healthz_and_csp():
    r = client.get("/healthz")
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_plan_schema(synthetic_planner_dir):
    r = client.post("/api/plan", json=BASE)
    assert r.status_code == 200, r.text
    body = r.json()
    assert 0 <= body["probability"] <= 1
    assert body["years"] == list(range(1, 13))
    assert set(body["percentiles"]) == {"p10", "p25", "p50", "p75", "p90"}
    assert len(body["fixed_rate"]["values"]) == 12
    assert 0 <= body["stress"]["probability"] <= 1
    assert body["label"] == "Based on past data. Not a prediction or a guarantee."


def test_plan_is_reproducible(synthetic_planner_dir):
    a = client.post("/api/plan", json=BASE).json()
    b = client.post("/api/plan", json=BASE).json()
    assert a["probability"] == b["probability"]


def test_plan_validation(synthetic_planner_dir):
    for bad in ({"years": 31}, {"goal_today": 5000}, {"step_up": 0.3}, {"w_equity": 1.5}, {"sip_month1": 2_000_000}):
        r = client.post("/api/plan", json={**BASE, **bad})
        assert r.status_code == 422, bad


def test_solve(synthetic_planner_dir):
    r = client.post("/api/plan/solve", json={**BASE, "target_prob": 0.8})
    assert r.status_code == 200
    body = r.json()
    assert body["reachable"] in (True, False)
    if body["reachable"]:
        assert body["sip_month1"] >= 0


def test_calibration(synthetic_planner_dir):
    r = client.get("/api/calibration")
    assert r.status_code == 200 and r.json()["available"] is True


def test_missing_planner_data(tmp_path, monkeypatch):
    monkeypatch.setenv("LAKSHYA_PLANNER_DIR", str(tmp_path / "nothing"))
    assert client.post("/api/plan", json=BASE).status_code == 503
    assert client.get("/api/calibration").status_code == 503
