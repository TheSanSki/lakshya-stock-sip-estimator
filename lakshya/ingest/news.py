"""Publisher RSS headlines: headline + link only, never article text (section 5.5).

Google News RSS search feeds are personal-use only and are enabled only in local mode (LAKSHYA_MODE=local).
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import feedparser

IST = ZoneInfo("Asia/Kolkata")
GOOGLE_NEWS = "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"


def _published(entry) -> datetime | None:
    for key in ("published", "updated", "pubDate"):
        raw = entry.get(key)
        if raw:
            try:
                dt = parsedate_to_datetime(raw)
            except (TypeError, ValueError):
                try:
                    dt = datetime.fromisoformat(raw)
                except ValueError:
                    continue
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt.astimezone(IST)
    return None


def headline_id(link: str, title: str) -> str:
    return hashlib.blake2b(f"{link}|{title}".encode(), digest_size=10).hexdigest()


def parse_feed(content: bytes | str, source: str) -> list[dict]:
    """-> records with id, published_at (IST ISO), source, title, link. Nothing else is kept."""
    parsed = feedparser.parse(content)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"could not parse feed {source}: {parsed.bozo_exception}")
    out = []
    for e in parsed.entries:
        title = re.sub(r"\s+", " ", (e.get("title") or "")).strip()
        link = (e.get("link") or "").strip()
        when = _published(e)
        if not title or not link.startswith(("http://", "https://")) or when is None:
            continue
        src = source
        if source == "Google News" and e.get("source") and e["source"].get("title"):
            src = e["source"]["title"]  # credit the original publisher
        out.append(
            {
                "id": headline_id(link, title),
                "published_at": when.isoformat(),
                "source": src,
                "title": title[:300],
                "link": link,
            }
        )
    return out


def google_news_url(query: str) -> str:
    return GOOGLE_NEWS.format(q=quote_plus(query))
