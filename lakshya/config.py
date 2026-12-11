"""Settings, modes and paths.

Two modes:
- ``public`` (default): the Render site and the GitHub Actions job. Uses the sample watchlist in
  ``config/sample_watchlist.toml`` and stores data under ``data/store``.
- ``local``: the owner's machine. Reads ``~/.lakshya/config.toml`` (personal watchlist and goals), stores data under
  ``~/.lakshya/store`` and enables Google News RSS.

Environment overrides (used by tests): ``LAKSHYA_STORE_DIR``, ``LAKSHYA_PLANNER_DIR``, ``LAKSHYA_HOME``,
``LAKSHYA_CACHE_DIR``, ``LAKSHYA_CONFIG_DIR``, ``LAKSHYA_RAW_DIR``.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_URL = "https://github.com/TheSanSki/lakshya-stock-sip-estimator"
USER_AGENT = f"Lakshya/1.0 (+{REPO_URL})"

DISCLAIMER = (
    "Lakshya is an educational tool. It does not provide investment advice and is not registered with SEBI. "
    "Past performance does not indicate future results."
)
# Market indices shown on the dashboard (end-of-day bars from the daily job).
INDEX_NAMES = {"^NSEI": "NIFTY 50", "^BSESN": "BSE SENSEX"}
DEFAULT_INDICES = ("^NSEI", "^BSESN")

PROJECTION_LABEL = "Based on past data. Not a prediction or a guarantee."


@dataclass(frozen=True)
class Fund:
    name: str
    scheme_code: str


@dataclass(frozen=True)
class Watchlist:
    stocks: list[str] = field(default_factory=list)
    funds: list[Fund] = field(default_factory=list)
    benchmark: str = "^NSEI"
    indices: list[str] = field(default_factory=lambda: list(DEFAULT_INDICES))


@dataclass(frozen=True)
class Settings:
    mode: str
    root: Path
    config_dir: Path
    raw_dir: Path
    planner_dir: Path
    store_dir: Path
    cache_dir: Path
    home_dir: Path

    @property
    def is_local(self) -> bool:
        return self.mode == "local"


def get_mode() -> str:
    mode = os.environ.get("LAKSHYA_MODE", "public").strip().lower()
    if mode not in {"public", "local"}:
        raise ValueError(f"LAKSHYA_MODE must be 'public' or 'local', got {mode!r}")
    return mode


def get_settings(mode: str | None = None) -> Settings:
    mode = mode or get_mode()
    home = Path(os.environ.get("LAKSHYA_HOME", Path.home() / ".lakshya"))
    default_store = home / "store" if mode == "local" else ROOT / "data" / "store"
    return Settings(
        mode=mode,
        root=ROOT,
        config_dir=Path(os.environ.get("LAKSHYA_CONFIG_DIR", ROOT / "config")),
        raw_dir=Path(os.environ.get("LAKSHYA_RAW_DIR", ROOT / "data" / "raw")),
        planner_dir=Path(os.environ.get("LAKSHYA_PLANNER_DIR", ROOT / "data" / "planner")),
        store_dir=Path(os.environ.get("LAKSHYA_STORE_DIR", default_store)),
        cache_dir=Path(os.environ.get("LAKSHYA_CACHE_DIR", ROOT / ".cache" / "http")),
        home_dir=home,
    )


def _parse_watchlist(data: dict) -> Watchlist:
    wl = data.get("watchlist", data)
    funds = [Fund(name=f["name"], scheme_code=str(f["scheme_code"])) for f in wl.get("funds", [])]
    return Watchlist(
        stocks=[s.strip().upper() for s in wl.get("stocks", [])],
        funds=funds,
        benchmark=wl.get("benchmark", "^NSEI"),
        indices=list(wl.get("indices", DEFAULT_INDICES)),
    )


def load_watchlist(settings: Settings | None = None) -> Watchlist:
    """Sample watchlist in public mode; the personal one from ``~/.lakshya/config.toml`` in local mode."""
    settings = settings or get_settings()
    if settings.is_local:
        personal = settings.home_dir / "config.toml"
        if personal.exists():
            with personal.open("rb") as fh:
                return _parse_watchlist(tomllib.load(fh))
    with (settings.config_dir / "sample_watchlist.toml").open("rb") as fh:
        return _parse_watchlist(tomllib.load(fh))


def load_local_config(settings: Settings | None = None) -> dict:
    """The owner's personal config (holdings, goals). Empty dict when absent or not in local mode."""
    settings = settings or get_settings()
    path = settings.home_dir / "config.toml"
    if not settings.is_local or not path.exists():
        return {}
    with path.open("rb") as fh:
        return tomllib.load(fh)
