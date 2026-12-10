"""Loughran-McDonald (2011) word-list baseline: score = (pos - neg) / (pos + neg + 1).

The master dictionary is a manual download (https://sraf.nd.edu/loughranmcdonald-master-dictionary/; free for
academic and non-commercial use, see its terms) saved as ``data/raw/lm/LoughranMcDonald_MasterDictionary.csv``.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

_WORD = re.compile(r"[a-z]+")


@dataclass(frozen=True)
class Lexicon:
    positive: frozenset[str]
    negative: frozenset[str]

    @classmethod
    def from_master_dictionary(cls, path: Path) -> Lexicon:
        pos, neg = set(), set()
        with Path(path).open(newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                w = (row.get("Word") or "").strip().lower()
                if not w:
                    continue
                if _flag(row.get("Positive")):
                    pos.add(w)
                if _flag(row.get("Negative")):
                    neg.add(w)
        if not pos or not neg:
            raise ValueError(f"{path} does not look like the LM master dictionary (no Positive/Negative words)")
        return cls(frozenset(pos), frozenset(neg))

    def counts(self, text: str) -> tuple[int, int]:
        words = _WORD.findall(text.lower())
        return sum(w in self.positive for w in words), sum(w in self.negative for w in words)

    def score(self, text: str) -> float:
        p, n = self.counts(text)
        return (p - n) / (p + n + 1)

    def label(self, text: str, threshold: float = 0.0) -> str:
        s = self.score(text)
        return "positive" if s > threshold else "negative" if s < -threshold else "neutral"


def _flag(v) -> bool:
    try:
        return float(v or 0) != 0
    except ValueError:
        return False


def default_lexicon_path(raw_dir: Path) -> Path:
    return raw_dir / "lm" / "LoughranMcDonald_MasterDictionary.csv"


def load_default(raw_dir: Path) -> Lexicon | None:
    path = default_lexicon_path(raw_dir)
    return Lexicon.from_master_dictionary(path) if path.exists() else None
