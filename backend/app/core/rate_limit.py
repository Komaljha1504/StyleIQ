"""Fixed-window rate limiter backed by Redis, with an in-process fallback when Redis is unavailable."""

from __future__ import annotations

import logging
import threading
import time

from app.core.config import get_settings
from app.core.errors import RateLimitError

logger = logging.getLogger(__name__)


class RateLimiter:
    def __init__(self) -> None:
        self._redis = None
        self._memory: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()
        url = get_settings().redis_url
        if url:
            try:
                import redis

                client = redis.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
                client.ping()
                self._redis = client
            except Exception as exc:  # noqa: BLE001 - redis is an optional dependency at runtime
                logger.warning("Redis unavailable, using in-memory rate limiting: %s", exc)

    @property
    def backend(self) -> str:
        return "redis" if self._redis is not None else "memory"

    def hit(self, key: str, limit: int, window_seconds: int) -> None:
        if limit <= 0:
            return
        window = int(time.time() // window_seconds)
        bucket = f"rl:{key}:{window}"
        count = self._incr(bucket, window_seconds)
        if count > limit:
            retry_after = window_seconds - int(time.time() % window_seconds)
            raise RateLimitError("Too many requests, please slow down",
                                 details={"limit": limit, "window_seconds": window_seconds,
                                          "retry_after": retry_after})

    def _incr(self, bucket: str, ttl: int) -> int:
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(bucket)
                pipe.expire(bucket, ttl)
                count, _ = pipe.execute()
                return int(count)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Redis rate-limit error, falling back to memory: %s", exc)
        with self._lock:
            now = time.time()
            count, expires = self._memory.get(bucket, (0, now + ttl))
            if expires < now:
                count, expires = 0, now + ttl
            self._memory[bucket] = (count + 1, expires)
            if len(self._memory) > 50_000:  # bound memory use
                self._memory = {k: v for k, v in self._memory.items() if v[1] >= now}
            return count + 1


_limiter: RateLimiter | None = None
_init_lock = threading.Lock()


def get_rate_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        with _init_lock:  # concurrent first requests must share one limiter (and one Redis connection)
            if _limiter is None:
                _limiter = RateLimiter()
    return _limiter
