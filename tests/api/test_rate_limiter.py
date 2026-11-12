"""Unit and integration tests for the in-memory rate limiting engine and HTTP enforcement."""

import time
from unittest.mock import patch
import pytest
from httpx import ASGITransport, AsyncClient
from app.core.config import get_settings
from app.core.rate_limit import InMemoryRateLimiter, get_rate_limiter
from app.main import app


@pytest.mark.asyncio
async def test_in_memory_rate_limiter_under_limit():
    """Verify rate limiter allows requests under configured limit and decrements remaining."""
    limiter = InMemoryRateLimiter()
    key = "test_client_1"

    limited, remaining, retry = await limiter.is_rate_limited(key, max_requests=3, window_seconds=60)
    assert limited is False
    assert remaining == 2
    assert retry == 0

    limited, remaining, retry = await limiter.is_rate_limited(key, max_requests=3, window_seconds=60)
    assert limited is False
    assert remaining == 1
    assert retry == 0

    limited, remaining, retry = await limiter.is_rate_limited(key, max_requests=3, window_seconds=60)
    assert limited is False
    assert remaining == 0
    assert retry == 0


@pytest.mark.asyncio
async def test_in_memory_rate_limiter_exceeds_limit():
    """Verify rate limiter blocks request when limit is reached and calculates retry_after."""
    limiter = InMemoryRateLimiter()
    key = "test_client_blocked"

    for _ in range(3):
        await limiter.is_rate_limited(key, max_requests=3, window_seconds=60)

    # 4th request must be blocked
    limited, remaining, retry = await limiter.is_rate_limited(key, max_requests=3, window_seconds=60)
    assert limited is True
    assert remaining == 0
    assert retry > 0
    assert retry <= 60


@pytest.mark.asyncio
async def test_in_memory_rate_limiter_window_slide():
    """Verify sliding window evicts expired timestamps and recovers capacity."""
    limiter = InMemoryRateLimiter()
    key = "test_client_slide"

    base_time = 1000.0
    with patch("time.monotonic", return_value=base_time):
        await limiter.is_rate_limited(key, max_requests=2, window_seconds=10)
        await limiter.is_rate_limited(key, max_requests=2, window_seconds=10)
        limited, _, _ = await limiter.is_rate_limited(key, max_requests=2, window_seconds=10)
        assert limited is True

    # Advance time beyond 10-second window
    with patch("time.monotonic", return_value=base_time + 11.0):
        limited, remaining, retry = await limiter.is_rate_limited(key, max_requests=2, window_seconds=10)
        assert limited is False
        assert remaining == 1


@pytest.mark.asyncio
async def test_in_memory_rate_limiter_key_isolation():
    """Verify different keys have independent buckets."""
    limiter = InMemoryRateLimiter()

    # Exhaust client A
    for _ in range(2):
        await limiter.is_rate_limited("client_a", max_requests=2, window_seconds=60)

    limited_a, _, _ = await limiter.is_rate_limited("client_a", max_requests=2, window_seconds=60)
    assert limited_a is True

    # Client B must remain unaffected
    limited_b, remaining_b, _ = await limiter.is_rate_limited("client_b", max_requests=2, window_seconds=60)
    assert limited_b is False
    assert remaining_b == 1


@pytest.mark.asyncio
async def test_in_memory_rate_limiter_reset_and_prune():
    """Verify reset clears all tracking and prune removes empty buckets."""
    limiter = InMemoryRateLimiter()
    await limiter.is_rate_limited("key1", max_requests=5, window_seconds=10)
    await limiter.is_rate_limited("key2", max_requests=5, window_seconds=10)
    assert len(limiter._history) == 2

    # Prune with future cutoff
    limiter._prune(cutoff=time.monotonic() + 100)
    assert len(limiter._history) == 0

    await limiter.is_rate_limited("key3", max_requests=5, window_seconds=10)
    assert len(limiter._history) == 1
    await limiter.reset()
    assert len(limiter._history) == 0


@pytest.mark.asyncio
async def test_http_rate_limit_enforcement_and_429(async_client: AsyncClient):
    """Verify FastAPI integration returns 429, Retry-After header, and rate limit telemetry."""
    settings = get_settings()
    limiter = get_rate_limiter()
    await limiter.reset()

    # Temporarily enable rate limiting for this test
    original_enabled = settings.RATE_LIMIT_ENABLED
    original_default = settings.RATE_LIMIT_DEFAULT_REQUESTS
    original_window = settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS

    settings.RATE_LIMIT_ENABLED = True
    settings.RATE_LIMIT_DEFAULT_REQUESTS = 3
    settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS = 30

    client_ip = "192.168.1.100"
    headers = {"X-Forwarded-For": client_ip}

    try:
        # First 3 requests to documents endpoint succeed
        for i in range(3):
            res = await async_client.get("/api/v1/documents", headers=headers)
            assert res.status_code == 200
            assert res.headers.get("X-RateLimit-Limit") is not None
            assert int(res.headers.get("X-RateLimit-Remaining")) == 2 - i

        # 4th request must be rate limited (429)
        res_limited = await async_client.get("/api/v1/documents", headers=headers)
        assert res_limited.status_code == 429
        assert "Retry-After" in res_limited.headers

        data = res_limited.json()
        assert data["success"] is False
        assert data["error"]["code"] == "RATE_LIMITED"
        assert "Rate limit exceeded" in data["error"]["message"]
        assert data["error"]["details"]["limit"] == 3
        assert data["error"]["details"]["retry_after"] > 0
        assert "meta" in data
        assert data["meta"]["request_id"] is not None

        # Different client IP must NOT be blocked
        res_other = await async_client.get("/api/v1/documents", headers={"X-Forwarded-For": "10.0.0.2"})
        assert res_other.status_code == 200

    finally:
        settings.RATE_LIMIT_ENABLED = original_enabled
        settings.RATE_LIMIT_DEFAULT_REQUESTS = original_default
        settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS = original_window
        await limiter.reset()
