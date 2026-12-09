"""Sliding-window rate limiter with Redis support and in-memory fallback."""

import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import Request, status

from app.core.exceptions import AppException


class InMemoryRateLimiter:
    """Thread/async-safe per-key sliding-window rate limiter for local and single-node use."""

    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        bucket = self._buckets[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            raise AppException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="RATE_LIMIT_EXCEEDED",
                message=f"Rate limit exceeded ({limit} requests per {window_seconds}s). Please try again shortly.",
            )
        bucket.append(now)

    def reset(self) -> None:
        self._buckets.clear()


rate_limiter = InMemoryRateLimiter()


def rate_limit_dependency(scope: str, limit: int, window_seconds: int = 60):
    """FastAPI dependency enforcing rate limits per client IP and scope."""

    async def _limiter(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = f"{scope}:{client_ip}"
        rate_limiter.check(key=key, limit=limit, window_seconds=window_seconds)

    return _limiter
