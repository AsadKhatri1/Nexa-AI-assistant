from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import HTTPException, Request, status

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RateLimiter:
    """Sliding-window rate limiter backed by Redis with automatic in-memory fallback."""

    def __init__(self) -> None:
        self._local_windows: dict[str, deque[float]] = defaultdict(deque)
        self._redis = None

    def set_redis(self, redis_client) -> None:
        self._redis = redis_client

    async def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return

        now = time.time()
        if self._redis is not None:
            try:
                redis_key = f"nexa:rl:{key}"
                pipe = self._redis.pipeline()
                pipe.zremrangebyscore(redis_key, 0, now - window_seconds)
                pipe.zadd(redis_key, {f"{now}:{id(pipe)}": now})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, window_seconds + 5)
                results = await pipe.execute()
                count = int(results[2])
                if count > limit:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please wait a moment and try again.",
                    )
                return
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning("Redis rate limiter fallback to memory: %s", exc)

        # In-memory fallback
        window = self._local_windows[key]
        cutoff = now - window_seconds
        while window and window[0] < cutoff:
            window.popleft()
        if len(window) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait a moment and try again.",
            )
        window.append(now)


rate_limiter = RateLimiter()


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


def rate_limit_dependency(scope: str, limit: Optional[int] = None):
    async def _enforce(request: Request) -> None:
        settings = get_settings()
        resolved_limit = limit or settings.rate_limit_requests_per_minute
        client_ip = get_client_ip(request)
        await rate_limiter.check(f"{scope}:{client_ip}", resolved_limit, 60)

    return _enforce
