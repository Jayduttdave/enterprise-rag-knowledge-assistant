"""Tests for security observability: rate limit events, auth failures, and log safety."""

import pytest
from httpx import AsyncClient
from app.core.config import get_settings
from app.observability.metrics import metrics
from app.observability.tracing import trace_buffer


@pytest.mark.asyncio
async def test_rate_limit_observability(async_client: AsyncClient, monkeypatch):
    """Verify that exceeding rate limits increments rate_limit_exceeded_total metric."""
    settings = get_settings()
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT_REQUESTS", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT_WINDOW_SECONDS", 60)

    metrics.reset()

    # Request 1 & 2 succeed
    headers = {"X-Forwarded-For": "198.51.100.42"}
    r1 = await async_client.get("/api/v1/documents", headers=headers)
    assert r1.status_code == 200
    r2 = await async_client.get("/api/v1/documents", headers=headers)
    assert r2.status_code == 200

    # Request 3 is blocked by rate limiter
    r3 = await async_client.get("/api/v1/documents", headers=headers)
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers

    # Verify rate limit telemetry increment
    assert metrics.rate_limit_exceeded_total.get() >= 1.0


@pytest.mark.asyncio
async def test_auth_failure_observability(async_client: AsyncClient, monkeypatch):
    """Verify that unauthenticated or invalid key requests increment auth_failures_total."""
    settings = get_settings()
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "API_KEYS", ["valid-secret-key-12345"])

    metrics.reset()

    # 1. Missing key
    r1 = await async_client.get("/api/v1/documents")
    assert r1.status_code == 401
    assert metrics.auth_failures_total.get() >= 1.0

    # 2. Invalid key (never leak raw key in responses or logs)
    r2 = await async_client.get("/api/v1/documents", headers={"X-API-Key": "invalid-attacker-key-99"})
    assert r2.status_code == 401
    assert "invalid-attacker-key-99" not in r2.text
    assert metrics.auth_failures_total.get() >= 2.0


@pytest.mark.asyncio
async def test_trace_buffer_security_redaction():
    """Verify trace buffer does not store sensitive keys, authorization headers, or raw vectors."""
    trace_buffer.clear()

    # Query with Authorization header
    headers = {
        "Authorization": "Bearer sensitive_token_xyz_999",
        "Cookie": "session=secret_session_cookie",
    }
    # Simulate a trace recorded with potentially sensitive metadata
    from app.observability.tracing import RequestTrace

    trace_buffer.record(
        RequestTrace(
            request_id="sec-trace-1",
            method="POST",
            route="/api/v1/ask",
            status_code=200,
            duration_ms=50.0,
            rag_metadata={
                "password": "DoNotStoreThisPassword",
                "api_key": "sk-1234567890abcdef1234",
                "vector": [0.1] * 384,
            },
        )
    )

    trace = trace_buffer.get_by_id("sec-trace-1")
    assert trace is not None

    # Sensitive values must be redacted in the trace output
    assert trace["rag_metadata"]["password"] == "[REDACTED]"
    assert trace["rag_metadata"]["api_key"] == "[REDACTED]"
    assert trace["rag_metadata"]["vector"] == "<redacted_vector: 384 dimensions>"

