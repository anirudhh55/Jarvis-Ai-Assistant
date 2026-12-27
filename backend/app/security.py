from collections import deque
import hashlib
import hmac
import ipaddress
import secrets
import threading
import time
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
MAX_SCRYPT_MEM = 32 * 1024 * 1024


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
        maxmem=MAX_SCRYPT_MEM,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, n_str, r_str, p_str, salt_hex, hash_hex = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=len(expected),
            maxmem=MAX_SCRYPT_MEM,
        )
        return hmac.compare_digest(derived, expected)
    except (ValueError, TypeError):
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def extract_client_ip(request: Request, trust_proxy_headers: bool) -> str:
    # Uvicorn resolves proxy headers into request.client only for trusted peers.
    # Reading X-Forwarded-For here would let direct clients bypass IP rate limits.
    _ = trust_proxy_headers
    return request.client.host if request.client else "unknown"


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    if host in {"localhost", "testclient"}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def verify_csrf_origin(request: Request, allowed_origins: list[str]) -> None:
    """Protect cookie-authenticated state-changing requests against CSRF."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    request_origin = f"{request.url.scheme}://{request.url.netloc}".rstrip("/")
    origin = request.headers.get("origin")
    if origin:
        normalized = origin.rstrip("/")
        if normalized == request_origin or normalized in allowed_origins:
            return
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")

    sec_fetch_site = request.headers.get("sec-fetch-site", "").strip().lower()
    if sec_fetch_site == "cross-site":
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")

    referer = request.headers.get("referer", "").strip()
    if referer:
        parsed = urlsplit(referer)
        if not parsed.scheme or not parsed.netloc:
            raise HTTPException(status_code=403, detail="Cross-origin request blocked.")
        referer_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        if referer_origin != request_origin and referer_origin not in allowed_origins:
            raise HTTPException(status_code=403, detail="Cross-origin request blocked.")


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter (use Redis/edge limits for multi-node deployments)."""

    def __init__(self, max_buckets: int = 10000) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._max_buckets = max_buckets
        self._calls = 0

    def check(self, key: str, limit: int, window_seconds: float = 60.0) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            self._calls += 1
            if self._calls % 500 == 0 or len(self._buckets) > self._max_buckets:
                stale_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] < cutoff]
                for stale in stale_keys:
                    self._buckets.pop(stale, None)
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a moment and try again.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._calls = 0


rate_limiter = InMemoryRateLimiter()
