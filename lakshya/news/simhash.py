"""Near-duplicate headlines: SimHash (Charikar 2002; Manku et al. 2007) + union-find (section 6.10)."""

from __future__ import annotations

import hashlib
import re
import string
from datetime import datetime, timedelta

BITS = 64
MAX_DISTANCE = 3
WINDOW = timedelta(hours=72)
_PUNCT = re.compile(f"[{re.escape(string.punctuation)}‘’“”–—…₹]")


def normalise(title: str, source: str | None = None) -> str:
    """Lower case, strip the trailing source suffix (e.g. ' - Economic Times') and punctuation."""
    t = title.strip()
    if source:
        t = re.sub(rf"\s+[-|–—]\s+{re.escape(source.strip())}\s*$", "", t, flags=re.IGNORECASE)
    t = _PUNCT.sub(" ", t.lower())
    return " ".join(t.split())


def _h(token: str) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode("utf-8")).digest()[:8], "big")


def shingles(text: str, k: int = 3) -> list[str]:
    words = text.split()
    if len(words) < k:
        return [" ".join(words)] if words else []
    return [" ".join(words[i : i + k]) for i in range(len(words) - k + 1)]


def simhash(text: str) -> int:
    """64-bit fingerprint over word 3-shingles of an already normalised title."""
    v = [0] * BITS
    for sh in shingles(text):
        h = _h(sh)
        for i in range(BITS):
            v[i] += 1 if (h >> i) & 1 else -1
    out = 0
    for i in range(BITS):
        if v[i] > 0:
            out |= 1 << i
    return out


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def cluster(items: list[dict]) -> dict[str, str]:
    """items: dicts with id, published_at (ISO), fingerprint (int). Returns {id: cluster_id}; the cluster id is the id
    of its earliest headline. Same story = Hamming distance <= 3 and published within 72 hours."""
    items = sorted(items, key=lambda x: (x["published_at"], x["id"]))
    times = [datetime.fromisoformat(x["published_at"]) for x in items]
    uf = UnionFind(len(items))
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if times[j] - times[i] > WINDOW:
                break
            if hamming(items[i]["fingerprint"], items[j]["fingerprint"]) <= MAX_DISTANCE:
                uf.union(i, j)
    # union keeps the smaller index (earliest) as root
    return {x["id"]: items[uf.find(i)]["id"] for i, x in enumerate(items)}
