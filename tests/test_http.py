import httpx
import pytest

from lakshya.ingest.http import CachedClient, FetchError


def test_cache_retry_and_dead_host(tmp_path):
    calls = {"ok": 0, "flaky": 0, "down": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "down.invalid":
            calls["down"] += 1
            raise httpx.ConnectTimeout("timeout", request=request)
        if path == "/flaky":
            calls["flaky"] += 1
            return httpx.Response(503 if calls["flaky"] < 2 else 200, content=b"later")
        if path == "/blocked":
            return httpx.Response(403)
        calls["ok"] += 1
        return httpx.Response(200, content=b"hello")

    c = CachedClient(tmp_path, backoff=0, min_interval=0, transport=httpx.MockTransport(handler))
    assert c.get_bytes("https://a.invalid/x") == b"hello"
    assert c.get_bytes("https://a.invalid/x") == b"hello"
    assert calls["ok"] == 1  # second call served from the on-disk cache
    assert c.get_bytes("https://a.invalid/flaky") == b"later"  # retried after a 503
    with pytest.raises(FetchError):
        c.get_bytes("https://a.invalid/blocked")
    with pytest.raises(FetchError):
        c.get_bytes("https://down.invalid/1")
    with pytest.raises(FetchError):
        c.get_bytes("https://down.invalid/2")
    assert calls["down"] == 3  # the second URL on a dead host is not tried at all
    assert c._client.headers["user-agent"].startswith("Lakshya/1.0")
