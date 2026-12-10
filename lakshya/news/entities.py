"""Map headlines to NSE symbols with an alias list (sections 5.6, 6.10).

Rules: whole-word, case-insensitive; the longest alias wins where matches overlap; aliases shorter than 3 characters
are ignored unless they are the exact NSE symbol written in upper case. A headline can map to several symbols.

Seed extra aliases from NSE's equity list (downloaded by hand):
    python -m lakshya.news.entities --seed-nse data/raw/EQUITY_L.csv
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path

_SUFFIXES = re.compile(r"\b(limited|ltd\.?|ltd)$", re.IGNORECASE)


@dataclass(frozen=True)
class Alias:
    symbol: str
    text: str
    pattern: re.Pattern


def _compile(alias: str, case_sensitive: bool) -> re.Pattern:
    flags = 0 if case_sensitive else re.IGNORECASE
    body = r"\s+".join(re.escape(part) for part in alias.split())
    return re.compile(rf"(?<![A-Za-z0-9&]){body}(?![A-Za-z0-9&])", flags)


class EntityMatcher:
    def __init__(self, pairs: list[tuple[str, str]]) -> None:
        aliases: list[Alias] = []
        seen = set()
        for symbol, alias in pairs:
            symbol, alias = symbol.strip().upper(), alias.strip()
            if not symbol or not alias or (symbol, alias.lower()) in seen:
                continue
            seen.add((symbol, alias.lower()))
            if len(alias) < 3:
                if alias != symbol:
                    continue  # short aliases only as the exact upper-case symbol
                aliases.append(Alias(symbol, alias, _compile(alias, case_sensitive=True)))
            else:
                aliases.append(Alias(symbol, alias, _compile(alias, case_sensitive=False)))
        # Each symbol is also an alias of itself.
        for symbol in {a.symbol for a in aliases}:
            if (symbol, symbol.lower()) not in seen:
                aliases.append(Alias(symbol, symbol, _compile(symbol, case_sensitive=len(symbol) < 3)))
        self.aliases = sorted(aliases, key=lambda a: len(a.text), reverse=True)

    @classmethod
    def from_csv(cls, path: Path) -> EntityMatcher:
        with Path(path).open(newline="", encoding="utf-8") as fh:
            return cls([(r["symbol"], r["alias"]) for r in csv.DictReader(fh)])

    def match(self, title: str) -> list[str]:
        """Symbols mentioned in ``title``, in order of first appearance."""
        taken: list[tuple[int, int]] = []
        found: list[tuple[int, str]] = []
        for a in self.aliases:  # longest first
            for m in a.pattern.finditer(title):
                s, e = m.span()
                if any(s < te and ts < e for ts, te in taken):
                    continue
                taken.append((s, e))
                found.append((s, a.symbol))
        out: list[str] = []
        for _, sym in sorted(found):
            if sym not in out:
                out.append(sym)
        return out


def seed_from_nse_equity_list(path: Path) -> list[tuple[str, str]]:
    """NSE's EQUITY_L.csv (columns include SYMBOL and 'NAME OF COMPANY') -> (symbol, name-without-Limited) pairs."""
    pairs = []
    with Path(path).open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            row = {k.strip().upper(): (v or "").strip() for k, v in row.items()}
            sym, name = row.get("SYMBOL"), row.get("NAME OF COMPANY")
            if sym and name:
                pairs.append((sym, _SUFFIXES.sub("", name).strip(" .,")))
    return pairs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed-nse", type=Path, required=True, help="NSE equity list CSV (manual download)")
    ap.add_argument("--aliases", type=Path, default=Path("config/aliases.csv"))
    args = ap.parse_args(argv)
    with args.aliases.open(newline="", encoding="utf-8") as fh:
        existing = [(r["symbol"], r["alias"]) for r in csv.DictReader(fh)]
    have = {(s, a.lower()) for s, a in existing}
    new = [(s, a) for s, a in seed_from_nse_equity_list(args.seed_nse) if (s, a.lower()) not in have]
    with args.aliases.open("a", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows(new)
    print(f"added {len(new)} aliases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
