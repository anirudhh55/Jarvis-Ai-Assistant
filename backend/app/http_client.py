from collections import OrderedDict
import threading
import time
from typing import Any

import httpx


class TTLCache:
    """Bounded thread-safe in-memory TTL cache for public tool lookups."""

    def __init__(self, max_size: int = 256) -> None:
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._max_size = max_size
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            self._store.move_to_end(key)
            return value

    def set(self, key: str, value: Any, ttl_seconds: float) -> None:
        expires_at = time.monotonic() + ttl_seconds
        with self._lock:
            self._store[key] = (expires_at, value)
            self._store.move_to_end(key)
            while len(self._store) > self._max_size:
                self._store.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_http_client: httpx.AsyncClient | None = None
weather_cache = TTLCache(max_size=256)
news_cache = TTLCache(max_size=128)
search_cache = TTLCache(max_size=256)


def create_http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(60.0, connect=10.0),
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=30.0),
        follow_redirects=True,
        headers={"User-Agent": "JARVIS-AI-Assistant/2.0"},
    )


async def init_http_client() -> None:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = create_http_client()


async def close_http_client() -> None:
    global _http_client
    if _http_client is not None and not _http_client.is_closed:
        await _http_client.aclose()
    _http_client = None


def get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = create_http_client()
    return _http_client
