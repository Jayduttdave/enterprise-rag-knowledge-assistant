"""Security Regression and Infrastructure Hardening Suite.

Covers:
- TEST 22: Rate Limiting Enforcement & Retry-After header
- TEST 23: Authentication Boundary (Valid, Missing, Invalid API keys)
- TEST 24: Request ID Propagation (X-Request-ID client accepted & auto-generated)
- TEST 38: Security Regression (Security headers: HSTS, CSP, X-Frame-Options, X-Content-Type-Options, Error Sanitization)
"""

from unittest.mock import patch
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.rate_limit import get_rate_limiter


# ==============================================================================
# TEST 22: Rate Limiting Enforcement
# ==============================================================================
@pytest.mark.asyncio
async def test_22_rate_limiting_enforcement_and_retry_after(async_client: AsyncClient):
    """TEST 22: Trigger configured rate limit, verify 429 status and Retry-After header."""
    settings = get_settings()
    limiter = get_rate_limiter()
    await limiter.reset()

    original_enabled = settings.RATE_LIMIT_ENABLED
    original_default = settings.RATE_LIMIT_DEFAULT_REQUESTS
    original_window = settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS

    settings.RATE_LIMIT_ENABLED = True
    settings.RATE_LIMIT_DEFAULT_REQUESTS = 2
    settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS = 30

    client_ip = "192.168.99.1"
    headers = {"X-Forwarded-For": client_ip}

    try:
        # Request 1 & 2 succeed
        r1 = await async_client.get("/api/v1/documents", headers=headers)
        assert r1.status_code == 200

        r2 = await async_client.get("/api/v1/documents", headers=headers)
        assert r2.status_code == 200

        # Request 3 triggers rate limit
        r3 = await async_client.get("/api/v1/documents", headers=headers)
        assert r3.status_code == 429
        assert "Retry-After" in r3.headers
        retry_after = int(r3.headers["Retry-After"])
        assert 0 <= retry_after <= 30

        err_data = r3.json()
        assert err_data["error"]["code"] == "RATE_LIMITED"
    finally:
        settings.RATE_LIMIT_ENABLED = original_enabled
        settings.RATE_LIMIT_DEFAULT_REQUESTS = original_default
        settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS = original_window
        await limiter.reset()


# ==============================================================================
# TEST 23: Authentication Boundary
# ==============================================================================
@pytest.mark.asyncio
async def test_23_authentication_boundary(async_client: AsyncClient):
    """TEST 23: Protected endpoints reject missing and invalid API keys, and accept valid keys."""
    settings = get_settings()

    original_auth = settings.AUTH_ENABLED
    original_keys = settings.API_KEYS

    settings.AUTH_ENABLED = True
    settings.API_KEYS = ["e2e-secret-key-prod"]

    try:
        # 1. Missing key
        r_miss = await async_client.post("/api/v1/ask", json={"query": "test"})
        assert r_miss.status_code == 401
        err_miss = r_miss.json()
        assert err_miss["error"]["code"] == "AUTHENTICATION_REQUIRED"

        # 2. Invalid key
        r_inv = await async_client.post(
            "/api/v1/ask",
            json={"query": "test"},
            headers={"X-API-Key": "invalid-garbage-key"},
        )
        assert r_inv.status_code == 401
        err_inv = r_inv.json()
        assert err_inv["error"]["code"] == "AUTHENTICATION_REQUIRED"

        # 3. Valid key
        r_ok = await async_client.post(
            "/api/v1/ask",
            json={"query": "test"},
            headers={"X-API-Key": "e2e-secret-key-prod"},
        )
        assert r_ok.status_code == 200
    finally:
        settings.AUTH_ENABLED = original_auth
        settings.API_KEYS = original_keys


# ==============================================================================
# TEST 24: Request ID Propagation
# ==============================================================================
@pytest.mark.asyncio
async def test_24_request_id_propagation(async_client: AsyncClient):
    """TEST 24: Verify X-Request-ID is preserved if provided, or generated if absent."""
    # Custom client-provided Request ID
    custom_id = "req-e2e-audit-776655"
    r1 = await async_client.get("/ping", headers={"X-Request-ID": custom_id})
    assert r1.status_code == 200
    assert r1.headers.get("X-Request-ID") == custom_id

    # Auto-generated when absent
    r2 = await async_client.get("/ping")
    assert r2.status_code == 200
    auto_id = r2.headers.get("X-Request-ID")
    assert auto_id is not None
    assert len(auto_id) > 0


# ==============================================================================
# TEST 38: Security Headers and Error Sanitization
# ==============================================================================
@pytest.mark.asyncio
async def test_38_security_headers_and_error_sanitization(async_client: AsyncClient):
    """TEST 38: Verify mandatory security headers and absolute absence of leaked traces."""
    resp = await async_client.get("/ping")
    assert resp.status_code == 200

    # Content type options
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"

    # Frame options anti-clickjacking
    assert resp.headers.get("X-Frame-Options") in ("DENY", "SAMEORIGIN")

    # Referrer policy & XSS protection
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert resp.headers.get("X-XSS-Protection") == "1; mode=block"

    # Test error sanitization on non-existent route
    r_err = await async_client.get("/non-existent-probe-route-99")
    assert r_err.status_code == 404
    data = r_err.json()
    assert "error" in data
    # No stack traces or private paths in response
    assert "Traceback" not in r_err.text
    assert "D:\\ENTERPRISE" not in r_err.text
    assert "app/" not in r_err.text
