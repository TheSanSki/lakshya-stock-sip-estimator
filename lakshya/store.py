"""The only module that reads or writes the data/store files (section 7).

Text files only. Writes are atomic (temp file + rename). Appends deduplicate on ``id`` or ``(date, symbol)``.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

PRICE_COLUMNS = ["date", "symbol", "open", "high", "low", "close", "adj_close", "volume"]


def atomic_write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_json(path: Path, obj) -> None:
    atomic_write_text(path, json.dumps(obj, indent=1, ensure_ascii=False, default=str) + "\n")


def read_json(path: Path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


# ---------- JSONL (announcements, news, alerts) ----------


def read_jsonl(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, records: Iterable[dict]) -> None:
    atomic_write_text(path, "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in records))


def _key(rec: dict, key: str | tuple[str, ...]):
    return tuple(rec[k] for k in key) if isinstance(key, tuple) else rec[key]


def merge_records(existing: list[dict], new: Iterable[dict], key: str | tuple[str, ...] = "id") -> list[dict]:
    """Union on ``key``; a new record replaces an existing one with the same key. Order: existing first."""
    out = {_key(r, key): r for r in existing}
    for r in new:
        out[_key(r, key)] = r
    return list(out.values())


def month_of(ts: str) -> str:
    return str(ts)[:7]


def append_partitioned(
    folder: Path, records: Iterable[dict], *, ts_field: str, key: str | tuple[str, ...] = "id"
) -> int:
    """Append records into ``folder/YYYY-MM.jsonl`` by their timestamp field, deduplicating. Returns new count."""
    by_month: dict[str, list[dict]] = {}
    for r in records:
        by_month.setdefault(month_of(r[ts_field]), []).append(r)
    added = 0
    for month, recs in by_month.items():
        path = Path(folder) / f"{month}.jsonl"
        existing = read_jsonl(path)
        merged = merge_records(existing, recs, key)
        added += len(merged) - len(existing)
        merged.sort(key=lambda r: str(r[ts_field]))
        write_jsonl(path, merged)
    return added


def read_partitioned(folder: Path, months: Iterable[str] | None = None) -> list[dict]:
    folder = Path(folder)
    if not folder.exists():
        return []
    files = sorted(folder.glob("*.jsonl"))
    if months is not None:
        wanted = set(months)
        files = [f for f in files if f.stem in wanted]
    out: list[dict] = []
    for f in files:
        out.extend(read_jsonl(f))
    return out


# ---------- prices ----------


def append_prices(store_dir: Path, df: pd.DataFrame) -> int:
    """Write bars into ``prices/YYYY-MM.csv``; deduplicate on (date, symbol), newest data wins."""
    if df.empty:
        return 0
    df = df[PRICE_COLUMNS].copy()
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    added = 0
    for month, part in df.groupby(df["date"].str[:7]):
        path = Path(store_dir) / "prices" / f"{month}.csv"
        old = (
            pd.read_csv(path, dtype={"date": str, "symbol": str})
            if path.exists()
            else pd.DataFrame(columns=PRICE_COLUMNS)
        )
        merged = pd.concat([old, part], ignore_index=True).drop_duplicates(["date", "symbol"], keep="last")
        merged = merged.sort_values(["date", "symbol"])
        added += len(merged) - len(old)
        buf = io.StringIO()
        merged.to_csv(buf, index=False, float_format="%.4f")
        atomic_write_text(path, buf.getvalue())
    return added


def read_prices(store_dir: Path) -> pd.DataFrame:
    folder = Path(store_dir) / "prices"
    files = sorted(folder.glob("*.csv")) if folder.exists() else []
    if not files:
        return pd.DataFrame(columns=PRICE_COLUMNS)
    df = pd.concat([pd.read_csv(f, dtype={"date": str, "symbol": str}) for f in files], ignore_index=True)
    return df.drop_duplicates(["date", "symbol"], keep="last").sort_values(["date", "symbol"]).reset_index(drop=True)


# ---------- status ----------


def now_utc() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def update_status(store_dir: Path, source: str, ok: bool, detail: str = "", when: str | None = None) -> dict:
    path = Path(store_dir) / "status.json"
    status = read_json(path, default={"sources": {}})
    entry = status["sources"].get(source, {})
    when = when or now_utc()
    entry["last_attempt"] = when
    entry["ok"] = ok
    entry["detail"] = detail
    if ok:
        entry["last_success"] = when
    status["sources"][source] = entry
    status["updated_at"] = when
    write_json(path, status)
    return status


def read_status(store_dir: Path) -> dict:
    return read_json(Path(store_dir) / "status.json", default={"sources": {}})


# ---------- manifest (data/raw/manifest.json) ----------


def update_manifest(path: Path, entry: dict) -> None:
    data = read_json(path, default={"datasets": []})
    data["datasets"] = [d for d in data["datasets"] if d.get("name") != entry["name"]] + [entry]
    write_json(path, data)
