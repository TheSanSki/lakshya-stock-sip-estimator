"""NSE corporate announcements from NSE's official RSS feeds (section 5.3). Never scrapes nseindia.com pages."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import feedparser

IST = ZoneInfo("Asia/Kolkata")
log = logging.getLogger(__name__)

# NSE attachment file names start with the trading symbol, e.g. .../corporate/TITAN_10122026235956_xyz.pdf
_SYMBOL_FROM_LINK = re.compile(r"/([A-Z0-9&\-]+)_\d{8,}")
_NSE_DATE_FORMATS = ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%a, %d %b %Y %H:%M:%S %z")


def parse_nse_time(text: str) -> datetime | None:
    text = (text or "").strip()
    for fmt in _NSE_DATE_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)
    return None


def symbol_from_link(link: str) -> str | None:
    m = _SYMBOL_FROM_LINK.search(link or "")
    return m.group(1) if m else None


def item_id(feed: str, link: str, title: str, published: str) -> str:
    return hashlib.blake2b(f"{feed}|{link}|{title}|{published}".encode(), digest_size=10).hexdigest()


def parse_feed(content: bytes | str, feed: str) -> list[dict]:
    """Parse one NSE RSS document into store records: id, published_at (IST), symbol, title, link, feed."""
    parsed = feedparser.parse(content)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"could not parse NSE feed {feed}: {parsed.bozo_exception}")
    out = []
    for e in parsed.entries:
        company = (e.get("title") or "").strip()
        desc = re.sub(r"\s+", " ", (e.get("description") or e.get("summary") or "")).strip()
        link = (e.get("link") or "").strip()
        published = parse_nse_time(e.get("published", "") or e.get("pubdate", ""))
        if not company or published is None:
            continue
        title = f"{company}: {desc}" if desc else company
        out.append(
            {
                "id": item_id(feed, link, title, published.isoformat()),
                "published_at": published.isoformat(),
                "symbol": symbol_from_link(link),
                "company": company,
                "title": title[:400],
                "link": link,
                "feed": feed,
            }
        )
    return out
