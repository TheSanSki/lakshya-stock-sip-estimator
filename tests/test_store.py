import pandas as pd

from lakshya import store


def test_atomic_write_and_no_temp_left(tmp_path):
    p = tmp_path / "a" / "b.json"
    store.write_json(p, {"x": 1})
    store.write_json(p, {"x": 2})
    assert store.read_json(p) == {"x": 2}
    assert [f.name for f in p.parent.iterdir()] == ["b.json"]


def test_partitioned_dedupe(tmp_path):
    recs = [{"id": "a", "t": "2026-01-05"}, {"id": "b", "t": "2026-02-01"}]
    assert store.append_partitioned(tmp_path, recs, ts_field="t") == 2
    assert store.append_partitioned(tmp_path, recs + [{"id": "c", "t": "2026-01-06"}], ts_field="t") == 1
    assert sorted(f.name for f in tmp_path.iterdir()) == ["2026-01.jsonl", "2026-02.jsonl"]
    assert [r["id"] for r in store.read_partitioned(tmp_path)] == ["a", "c", "b"]


def test_prices_dedupe_on_date_symbol(tmp_path):
    df = pd.DataFrame(
        {
            "date": ["2026-01-02", "2026-01-02"],
            "symbol": ["A", "B"],
            "open": 1,
            "high": 1,
            "low": 1,
            "close": [1.0, 2.0],
            "adj_close": 1,
            "volume": 5,
        }
    )
    assert store.append_prices(tmp_path, df) == 2
    df.loc[0, "close"] = 9.0
    assert store.append_prices(tmp_path, df) == 0
    out = store.read_prices(tmp_path)
    assert len(out) == 2 and out.loc[out.symbol == "A", "close"].iloc[0] == 9.0


def test_status(tmp_path):
    store.update_status(tmp_path, "prices", True, "ok", when="2026-01-01T00:00:00+00:00")
    s = store.update_status(tmp_path, "prices", False, "boom", when="2026-01-02T00:00:00+00:00")
    e = s["sources"]["prices"]
    assert e["ok"] is False and e["last_success"] == "2026-01-01T00:00:00+00:00"
