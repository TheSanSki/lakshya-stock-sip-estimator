"""The one HTTP client every fetch goes through.

- Descriptive User-Agent, timeouts, 3 retries with exponential backoff.
- On-disk cache keyed by URL + date (so a re-run on the same day never re-downloads).
- At most one request per second per host.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import httpx

from lakshya.config import USER_AGENT, get_settings

log = logging.getLogger(__name__)


class FetchError(RuntimeError):
    pass


class CachedClient:
    def __init__(
        self,
        cache_dir: Path | None = None,
        *,
        retries: int = 3,
        backoff: float = 1.0,
        min_interval: float = 1.0,
        timeout: float = 20.0,
        transport: httpx.BaseTransport | None = None,
        today: date | None = None,
    ) -> None:
        self.cache_dir = cache_dir or get_settings().cache_dir
        self.retries = retries
        self.backoff = backoff
        self.min_interval = min_interval
        self.today = today
        self._last_request: dict[str, float] = {}
        self._dead_hosts: set[str] = set()  # hosts that timed out or refused every retry: skip them for this run
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> CachedClient:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _cache_path(self, url: str) -> Path:
        day = (self.today or date.today()).isoformat()
        key = hashlib.sha256(f"{url}|{day}".encode()).hexdigest()[:32]
        return self.cache_dir / day / key

    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc
        last = self._last_request.get(host)
        if last is not None:
            wait = self.min_interval - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
        self._last_request[host] = time.monotonic()

    def get_bytes(self, url: str, *, use_cache: bool = True) -> bytes:
        path = self._cache_path(url)
        if use_cache and path.exists():
            return path.read_bytes()
        host = urlparse(url).netloc
        if host in self._dead_hosts:
            raise FetchError(f"{host} was unreachable earlier in this run; skipped {url}")
        err: Exception | None = None
        network_failure = False
        for attempt in range(self.retries):
            self._throttle(url)
            try:
                resp = self._client.get(url)
                if resp.status_code == 200:
                    if use_cache:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        tmp = path.with_suffix(".tmp")
                        tmp.write_bytes(resp.content)
                        tmp.replace(path)
                    return resp.content
                err = FetchError(f"HTTP {resp.status_code} for {url}")
                if 400 <= resp.status_code < 500 and resp.status_code != 429:
                    break  # client errors (e.g. 403 block) are not retried
            except httpx.HTTPError as exc:
                err = exc
                network_failure = isinstance(exc, httpx.TransportError)
            if attempt < self.retries - 1:
                time.sleep(self.backoff * (2**attempt))
        if network_failure:
            self._dead_hosts.add(host)
        log.warning("fetch failed: %s (%s)", url, err)
        raise FetchError(str(err)) from err

    def get_json(self, url: str, *, use_cache: bool = True):
        import json

        return json.loads(self.get_bytes(url, use_cache=use_cache))
