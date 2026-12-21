"""Lightweight in-memory sliding-window IP rate limiter for public ticket submissions."""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    """Thread-safe-enough single-process sliding-window rate limiter keyed by client IP."""

    def __init__(
        self,
        max_requests: int = 20,
        window_seconds: float = 3600.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock or time.monotonic
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, client_key: str) -> None:
        """Record a request for `client_key` or raise HTTP 429 if the window limit is exceeded."""
        if self.max_requests <= 0:
            return

        now = self._clock()
        cutoff = now - self.window_seconds
        bucket = self._buckets[client_key]

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, math.ceil(self.window_seconds - (now - bucket[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Rate limit exceeded: maximum {self.max_requests} requests per "
                    f"{int(self.window_seconds)} seconds."
                ),
                headers={"Retry-After": str(retry_after)},
            )

        bucket.append(now)

    def reset(self) -> None:
        """Clear all tracked request timestamps."""
        self._buckets.clear()


def _extract_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_hop = forwarded_for.split(",")[0].strip()
        if first_hop:
            return first_hop
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def enforce_ticket_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing the sliding-window rate limit per client IP."""
    limiter: SlidingWindowRateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        settings = getattr(request.app.state, "settings", None) or get_settings()
        limiter = SlidingWindowRateLimiter(max_requests=settings.rate_limit_per_hour)
        request.app.state.rate_limiter = limiter

    limiter.check(_extract_client_ip(request))
