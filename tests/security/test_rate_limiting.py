"""Security tests verifying rate limiting mechanics, sliding window enforcement, and key isolation."""

import asyncio
import pytest

from app.core.rate_limit import InMemoryRateLimiter


class TestRateLimiterSecurity:
    """Rigorous verification of in-memory rate limiting defenses against denial-of-service."""

    @pytest.fixture
    def limiter(self):
        return InMemoryRateLimiter()

    @pytest.mark.asyncio
    async def test_sliding_window_enforces_max_requests(self, limiter):
        """Verify that requests within limit are allowed and exceeding requests are blocked."""
        key = "client-ip-192.168.1.100"
        max_requests = 5
        window_seconds = 10

        # First 5 requests must succeed
        for i in range(max_requests):
            is_limited, remaining, retry_after = await limiter.is_rate_limited(
                key=key, max_requests=max_requests, window_seconds=window_seconds
            )
            assert is_limited is False
            assert remaining == max_requests - (i + 1)
            assert retry_after == 0

        # 6th request must be rejected
        is_limited, remaining, retry_after = await limiter.is_rate_limited(
            key=key, max_requests=max_requests, window_seconds=window_seconds
        )
        assert is_limited is True
        assert remaining == 0
        assert retry_after > 0

    @pytest.mark.asyncio
    async def test_key_isolation_between_clients(self, limiter):
        """Verify that rate limit exhaustion for Client A does NOT affect Client B."""
        key_a = "client-user-alice"
        key_b = "client-user-bob"
        max_requests = 3
        window = 10

        # Exhaust Alice's quota
        for _ in range(max_requests):
            await limiter.is_rate_limited(key=key_a, max_requests=max_requests, window_seconds=window)

        is_limited_a, _, _ = await limiter.is_rate_limited(key=key_a, max_requests=max_requests, window_seconds=window)
        assert is_limited_a is True

        # Bob should still be unthrottled
        is_limited_b, remaining_b, _ = await limiter.is_rate_limited(key=key_b, max_requests=max_requests, window_seconds=window)
        assert is_limited_b is False
        assert remaining_b == max_requests - 1

    @pytest.mark.asyncio
    async def test_limiter_reset(self, limiter):
        """Verify that limiter reset clears history and restores full quota."""
        key = "client-test-reset"
        for _ in range(5):
            await limiter.is_rate_limited(key=key, max_requests=5, window_seconds=10)

        is_limited, _, _ = await limiter.is_rate_limited(key=key, max_requests=5, window_seconds=10)
        assert is_limited is True

        await limiter.reset()

        is_limited_after, remaining_after, _ = await limiter.is_rate_limited(
            key=key, max_requests=5, window_seconds=10
        )
        assert is_limited_after is False
        assert remaining_after == 4

    @pytest.mark.asyncio
    async def test_concurrent_requests_safety(self, limiter):
        """Verify that concurrent requests under asyncio do not cause race conditions in quota counts."""
        key = "client-concurrent"
        max_requests = 20
        window = 10

        # Launch 20 concurrent requests
        tasks = [
            limiter.is_rate_limited(key=key, max_requests=max_requests, window_seconds=window)
            for _ in range(max_requests)
        ]
        results = await asyncio.gather(*tasks)

        # All 20 should be accepted
        assert all(res[0] is False for res in results)

        # The 21st must be rate limited
        is_limited, remaining, retry_after = await limiter.is_rate_limited(
            key=key, max_requests=max_requests, window_seconds=window
        )
        assert is_limited is True
        assert remaining == 0
        assert retry_after > 0

