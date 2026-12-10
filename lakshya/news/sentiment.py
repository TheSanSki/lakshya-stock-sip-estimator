"""Headline tone with a FinBERT model (section 6.10). Jobs only: needs torch + transformers, never on Render.

Model choice and licence notes: docs/DECISIONS.md. Output per headline: label, p_pos, p_neg, p_neu, score = p_pos - p_neg.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache

MODEL_ID = "tahp0604/finbert-sentfin"
FALLBACK_MODEL_ID = "ProsusAI/finbert"
MAX_LENGTH = 64
BATCH_SIZE = 32


def _canonical(label: str) -> str:
    low = label.lower()
    for k in ("positive", "negative", "neutral"):
        if k in low:
            return k
    raise ValueError(f"unexpected model label {label!r}")


@lru_cache(maxsize=2)
def _load(model_id: str):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForSequenceClassification.from_pretrained(model_id)
    model.eval()
    torch.set_num_threads(max(1, torch.get_num_threads()))
    labels = {i: _canonical(lbl) for i, lbl in model.config.id2label.items()}
    if sorted(labels.values()) != ["negative", "neutral", "positive"]:
        raise ValueError(f"{model_id} labels are {model.config.id2label}, expected positive/negative/neutral")
    return tok, model, labels


def score_texts(texts: Sequence[str], model_id: str = MODEL_ID) -> list[dict]:
    import torch

    tok, model, labels = _load(model_id)
    out: list[dict] = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = list(texts[i : i + BATCH_SIZE])
        enc = tok(batch, padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt")
        with torch.no_grad():
            probs = torch.softmax(model(**enc).logits, dim=-1).cpu().numpy()
        for row in probs:
            p = {labels[j]: float(row[j]) for j in range(len(row))}
            label = max(p, key=p.get)
            out.append(
                {
                    "label": label,
                    "p_pos": round(p["positive"], 4),
                    "p_neg": round(p["negative"], 4),
                    "p_neu": round(p["neutral"], 4),
                    "score": round(p["positive"] - p["negative"], 4),
                }
            )
    return out


def available() -> bool:
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError:
        return False
    return True
