"""Evaluate the sentiment model and the Loughran-McDonald baseline (section 6.10).

    python -m lakshya.jobs.evaluate_sentiment [--write-methods]

Datasets:
  (a) SEntFiN 1.0 test split - used only if its licence permits download (unverified, so skipped; docs/DECISIONS.md)
  (b) data/raw/labelled_headlines.csv - 200 recent headlines labelled by the owner.

Prints accuracy and macro-F1 for each. With --write-methods, replaces the results block in docs/METHODS.md.
Never reports a number that was not computed here.
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

from lakshya.config import get_settings
from lakshya.news import sentiment
from lakshya.news.lexicon import load_default
from lakshya.store import atomic_write_text

LABELS = ("positive", "negative", "neutral")
BEGIN, END = "<!-- sentiment-eval:begin -->", "<!-- sentiment-eval:end -->"


def accuracy(y_true: list[str], y_pred: list[str]) -> float:
    return sum(a == b for a, b in zip(y_true, y_pred, strict=True)) / len(y_true)


def macro_f1(y_true: list[str], y_pred: list[str], labels=LABELS) -> float:
    f1s = []
    for lab in labels:
        tp = sum(t == lab and p == lab for t, p in zip(y_true, y_pred, strict=True))
        fp = sum(t != lab and p == lab for t, p in zip(y_true, y_pred, strict=True))
        fn = sum(t == lab and p != lab for t, p in zip(y_true, y_pred, strict=True))
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return sum(f1s) / len(f1s)


def read_labelled(path: Path) -> tuple[list[str], list[str]]:
    titles, labels = [], []
    with path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            lab = (row.get("label") or "").strip().lower()
            if row.get("title") and lab in LABELS:
                titles.append(row["title"].strip())
                labels.append(lab)
    return titles, labels


def evaluate(titles: list[str], labels: list[str], raw_dir: Path) -> list[dict]:
    rows = []
    if sentiment.available():
        pred = [s["label"] for s in sentiment.score_texts(titles)]
        rows.append(
            {"system": sentiment.MODEL_ID, "accuracy": accuracy(labels, pred), "macro_f1": macro_f1(labels, pred)}
        )
    lex = load_default(raw_dir)
    if lex is not None:
        pred = [lex.label(t) for t in titles]
        rows.append(
            {
                "system": "Loughran-McDonald lexicon",
                "accuracy": accuracy(labels, pred),
                "macro_f1": macro_f1(labels, pred),
            }
        )
    return rows


def write_methods(path: Path, text: str) -> None:
    doc = path.read_text(encoding="utf-8")
    if BEGIN not in doc or END not in doc:
        raise SystemExit(f"{path} lacks the {BEGIN} ... {END} markers")
    head, rest = doc.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    atomic_write_text(path, f"{head}{BEGIN}\n{text}\n{END}{tail}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write-methods", action="store_true")
    args = ap.parse_args(argv)
    s = get_settings("public")
    path = s.raw_dir / "labelled_headlines.csv"
    titles, labels = read_labelled(path) if path.exists() else ([], [])
    lines = [f"Evaluated {date.today().isoformat()}.", ""]
    lines.append("(a) SEntFiN 1.0 test split: not evaluated; its licence could not be verified (docs/DECISIONS.md).")
    if len(titles) < 20:
        lines.append(
            f"(b) Owner-labelled headlines: not evaluated; {len(titles)} labelled rows in {path.name} (need 200)."
        )
    else:
        rows = evaluate(titles, labels, s.raw_dir)
        if not rows:
            lines.append(
                "(b) Owner-labelled headlines: no system available (install torch/transformers or the LM dictionary)."
            )
        else:
            lines += [
                f"(b) Owner-labelled headlines, n = {len(titles)}:",
                "",
                "| System | Accuracy | Macro-F1 |",
                "| --- | --- | --- |",
            ]
            lines += [f"| {r['system']} | {r['accuracy']:.3f} | {r['macro_f1']:.3f} |" for r in rows]
    text = "\n".join(lines)
    print(text)
    if args.write_methods:
        write_methods(s.root / "docs" / "METHODS.md", text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
