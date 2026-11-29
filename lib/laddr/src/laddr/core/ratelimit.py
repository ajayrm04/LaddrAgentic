"""Lightweight rate limiting for cost-bearing API endpoints.

Only the endpoints that can spend money (job/prompt/batch submission) are
limited. Limits are a fixed window counter stored in Redis when available so
they are shared across API replicas; otherwise an in-process fallback is used.

Failure policy: if the Redis backend is unreachable the limiter *fails open*
and logs once. Blocking legitimate work because the rate-limit store is down
would be worse than briefly losing the limit.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after: int
    limit: int


class _MemoryBackend:
    def __init__(self) -> None:
        self._data: dict[str, tuple[int, float]] = {}
        self._lock = asyncio.Lock()
        self._last_prune = time.monotonic()

    async def incr(self, key: str, window: int) -> tuple[int, int]:
        now = time.monotonic()
        async with self._lock:
            # Opportunistic prune so the dict cannot grow without bound.
            if now - self._last_prune > 300:
                self._data = {k: v for k, v in self._data.items() if v[1] > now}
                self._last_prune = now

            count, reset_at = self._data.get(key, (0, now + window))
            if reset_at <= now:
                count, reset_at = 0, now + window
            count += 1
            self._data[key] = (count, reset_at)
            return count, max(0, int(reset_at - now))


class _RedisBackend:
    def __init__(self, client: Any) -> None:
        self._client = client

    async def incr(self, key: str, window: int) -> tuple[int, int]:
        pipe = self._client.pipeline()
        pipe.incr(key)
        pipe.expire(key, window, nx=True)
        pipe.ttl(key)
        count, _, ttl = await pipe.execute()
        ttl = int(ttl) if ttl and int(ttl) > 0 else window
        return int(count), ttl


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int, backend: Any, scope_prefix: str = "laddr:rl"):
        self.limit = max(1, int(limit))
        self.window = max(1, int(window_seconds))
        self._backend = backend
        self._prefix = scope_prefix
        self._degraded = False

    async def hit(self, key: str) -> RateLimitResult:
        redis_key = f"{self._prefix}:{key}"
        try:
            count, ttl = await self._backend.incr(redis_key, self.window)
            if self._degraded:
                logger.info("Rate limiter backend recovered")
                self._degraded = False
        except Exception:
            if not self._degraded:
                logger.warning(
                    "Rate limiter backend unavailable; allowing requests (fail-open)",
                    exc_info=True,
                )
                self._degraded = True
            return RateLimitResult(True, self.limit, 0, self.limit)

        remaining = max(0, self.limit - count)
        return RateLimitResult(count <= self.limit, remaining, ttl, self.limit)


_limiter: RateLimiter | None = None
_init_lock = asyncio.Lock()


async def configure_rate_limiter(
    *,
    enabled: bool,
    limit: int,
    window_seconds: int,
    redis_url: str | None,
) -> None:
    """(Re)configure the module-level limiter. Safe to call on startup."""
    global _limiter
    async with _init_lock:
        if not enabled or limit <= 0:
            _limiter = None
            return

        backend: Any = None
        if redis_url:
            try:
                import redis.asyncio as aioredis  # type: ignore

                client = aioredis.from_url(redis_url, encoding="utf-8", decode_responses=True)
                await asyncio.wait_for(client.ping(), timeout=3)
                backend = _RedisBackend(client)
                logger.info("Rate limiting: Redis backend (%s req / %ss)", limit, window_seconds)
            except Exception:
                logger.warning(
                    "Rate limiting: Redis unavailable, using in-process backend",
                    exc_info=True,
                )
                backend = None

        if backend is None:
            backend = _MemoryBackend()
            logger.info("Rate limiting: in-process backend (%s req / %ss)", limit, window_seconds)

        _limiter = RateLimiter(limit=limit, window_seconds=window_seconds, backend=backend)


def get_rate_limiter() -> RateLimiter | None:
    return _limiter


def client_ip(request: Any, trust_proxy_headers: bool = True) -> str:
    """Best-effort client identity for rate limiting.

    ``X-Real-IP`` is set (and therefore overwritten) by the dashboard nginx for
    every proxied request, so a client cannot spoof it through the public
    entry point. Direct API access should not be publicly exposed.
    """
    if trust_proxy_headers:
        real_ip = request.headers.get("x-real-ip") or request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()
        forwarded = request.headers.get("x-forwarded-for") or request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return getattr(getattr(request, "client", None), "host", None) or "unknown"
