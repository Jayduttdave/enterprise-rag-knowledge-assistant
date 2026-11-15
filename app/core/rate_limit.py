"""
Application-level rate limiting engine and abstractions.

NOTICE:
This implementation is process-local and in-memory. It must be replaced by a
shared store such as Redis for multi-instance production deployment across
clustered container replicas.
"""

from abc import ABC, abstractmethod
import asyncio
from collections import deque
import time
from typing import Callable, Deque, Dict, Optional, Tuple
from fastapi import Depends, Request, Response
from app.core.config import get_settings
from app.core.errors import RateLimitExceededError
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics

logger = get_logger(__name__)


class BaseRateLimiter(ABC):
    """Abstract rate limiter interface allowing in-memory or Redis backends."""

    @abstractmethod
    async def is_rate_limited(
        self,
        key: str,
        max_requests: int,
        window_seconds: int,
    ) -> Tuple[bool, int, int]:
        """
        Check whether an identifier has exceeded its rate limit.
        
        Returns:
            Tuple[is_limited (bool), remaining_requests (int), retry_after_seconds (int)]
        """
        pass

    @abstractmethod
    async def reset(self) -> None:
        """Clear rate limit counters (for test isolation)."""
        pass


class InMemoryRateLimiter(BaseRateLimiter):
    """
    Sliding window in-memory rate limiter using monotonic timestamps.
    
    Thread-safe and async-safe via asyncio.Lock.
    Process-local only; not shared across multiple worker processes.
    """

    def __init__(self):
        self._history: Dict[str, Deque[float]] = {}
        self._lock = asyncio.Lock()
        self._last_prune = time.monotonic()

    async def is_rate_limited(
        self,
        key: str,
        max_requests: int,
        window_seconds: int,
    ) -> Tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - window_seconds

        async with self._lock:
            # Periodic prune of stale buckets every 60 seconds
            if now - self._last_prune > 60:
                self._prune(cutoff)
                self._last_prune = now

            if key not in self._history:
                self._history[key] = deque()

            bucket = self._history[key]

            # Evict timestamps outside current sliding window
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_requests:
                earliest = bucket[0]
                retry_after = max(1, int(window_seconds - (now - earliest)))
                return True, 0, retry_after

            bucket.append(now)
            remaining = max_requests - len(bucket)
            return False, remaining, 0

    def _prune(self, cutoff: float) -> None:
        stale_keys = []
        for k, b in self._history.items():
            while b and b[0] <= cutoff:
                b.popleft()
            if not b:
                stale_keys.append(k)
        for k in stale_keys:
            del self._history[k]

    async def reset(self) -> None:
        async with self._lock:
            self._history.clear()


_global_limiter = InMemoryRateLimiter()


def get_rate_limiter() -> BaseRateLimiter:
    return _global_limiter


def rate_limit(
    max_requests: Optional[int] = None,
    window_seconds: Optional[int] = None,
    tier: Optional[str] = None,
) -> Callable:
    """
    FastAPI dependency factory enforcing rate limits on specific routes.
    
    If RATE_LIMIT_ENABLED is False (e.g. testing default), requests pass through unrestricted.
    Tier can be 'default' or 'expensive'.
    """

    async def dependency(
        request: Request,
        response: Response,
        limiter: BaseRateLimiter = Depends(get_rate_limiter),
    ) -> None:
        settings = get_settings()
        if not settings.RATE_LIMIT_ENABLED:
            return

        if tier == "expensive":
            effective_limit = max_requests or settings.RATE_LIMIT_EXPENSIVE_REQUESTS
            effective_window = window_seconds or settings.RATE_LIMIT_EXPENSIVE_WINDOW_SECONDS
        else:
            effective_limit = max_requests or settings.RATE_LIMIT_DEFAULT_REQUESTS
            effective_window = window_seconds or settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS

        # Key client by principal ID if authenticated, else client IP
        principal = getattr(request.state, "principal", None)
        if principal and principal.is_authenticated:
            client_id = f"user:{principal.principal_id}"
        else:
            forwarded = request.headers.get("X-Forwarded-For")
            client_ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
            client_id = f"ip:{client_ip}"

        route_key = f"{client_id}:{request.method}:{request.url.path}"
        limited, remaining, retry_after = await limiter.is_rate_limited(
            key=route_key,
            max_requests=effective_limit,
            window_seconds=effective_window,
        )

        response.headers["X-RateLimit-Limit"] = str(effective_limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Window"] = f"{effective_window}s"

        if limited:
            metrics.rate_limit_exceeded_total.inc()
            log_event(
                logger=logger,
                event_name=EventName.RATE_LIMIT_EXCEEDED,
                message=(
                    f"Rate limit exceeded for '{client_id}' on {request.method} {request.url.path} "
                    f"(Limit: {effective_limit}/{effective_window}s, Retry-After: {retry_after}s)"
                ),
                level=30,  # WARNING
                extra={"client_id": client_id, "retry_after": retry_after, "limit": effective_limit},
            )
            raise RateLimitExceededError(
                retry_after=retry_after,
                details={
                    "limit": effective_limit,
                    "window_seconds": effective_window,
                    "client_id": client_id,
                },
            )

    return dependency
