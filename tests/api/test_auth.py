"""Unit and API integration tests for authentication abstractions and API key verification."""

import hmac
from unittest.mock import patch
import pytest
from httpx import AsyncClient
from app.core.auth import (
    AuthenticatedPrincipal,
    AuthenticationManager,
    get_auth_manager,
)
from app.core.config import get_settings
from app.core.errors import AuthenticationRequiredError


def test_auth_manager_disabled_returns_anonymous_principal():
    """Verify auth manager returns anonymous principal when AUTH_ENABLED=False."""
    settings = get_settings()
    manager = AuthenticationManager()

    with patch.object(settings, "AUTH_ENABLED", False):
        principal = manager.validate_key(None)
        assert principal is not None
        assert principal.principal_id == "anonymous-dev-user"
        assert principal.is_authenticated is False
        assert "admin" in principal.roles


def test_auth_manager_enabled_requires_key():
    """Verify auth manager raises AuthenticationRequiredError when key is missing or empty."""
    settings = get_settings()
    manager = AuthenticationManager()

    with patch.object(settings, "AUTH_ENABLED", True):
        with pytest.raises(AuthenticationRequiredError) as exc_info:
            manager.validate_key(None)
        assert exc_info.value.status_code == 401
        assert exc_info.value.error_code == "AUTHENTICATION_REQUIRED"

        with pytest.raises(AuthenticationRequiredError):
            manager.validate_key("   ")


def test_auth_manager_validates_configured_keys():
    """Verify configured keys are authenticated and invalid keys are rejected."""
    settings = get_settings()
    manager = AuthenticationManager()

    with patch.object(settings, "AUTH_ENABLED", True), \
         patch.object(settings, "API_KEYS", ["secret-key-alpha", "secret-key-beta"]):
        # Match alpha
        principal_a = manager.validate_key("secret-key-alpha")
        assert principal_a.is_authenticated is True
        assert principal_a.auth_method == "api_key"
        assert principal_a.principal_id.startswith("key-")

        # Match beta with whitespace
        principal_b = manager.validate_key("  secret-key-beta  ")
        assert principal_b.is_authenticated is True

        # Reject invalid key
        with pytest.raises(AuthenticationRequiredError):
            manager.validate_key("wrong-key-gamma")


def test_auth_manager_uses_constant_time_comparison():
    """Verify key verification calls hmac.compare_digest for constant-time security."""
    settings = get_settings()
    manager = AuthenticationManager()

    with patch.object(settings, "AUTH_ENABLED", True), \
         patch.object(settings, "API_KEYS", ["known-secret-token"]), \
         patch("hmac.compare_digest", wraps=hmac.compare_digest) as mock_compare:
        principal = manager.validate_key("known-secret-token")
        assert principal.is_authenticated is True
        assert mock_compare.called


@pytest.mark.asyncio
async def test_api_auth_disabled_allows_unauthenticated_requests(async_client: AsyncClient):
    """Verify endpoint access succeeds without API key when AUTH_ENABLED=False."""
    settings = get_settings()
    with patch.object(settings, "AUTH_ENABLED", False):
        response = await async_client.get("/api/v1/documents")
        assert response.status_code == 200


@pytest.mark.asyncio
async def test_api_auth_enabled_rejects_missing_key(async_client: AsyncClient):
    """Verify endpoint returns 401 UNAUTHORIZED when AUTH_ENABLED=True and key is missing."""
    settings = get_settings()
    with patch.object(settings, "AUTH_ENABLED", True), \
         patch.object(settings, "API_KEYS", ["valid-enterprise-key"]):
        response = await async_client.get("/api/v1/documents")
        assert response.status_code == 401

        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "AUTHENTICATION_REQUIRED"
        assert "Authentication required" in data["error"]["message"]
        assert "request_id" in data["meta"]


@pytest.mark.asyncio
async def test_api_auth_enabled_rejects_invalid_key(async_client: AsyncClient):
    """Verify endpoint returns 401 UNAUTHORIZED when invalid key is provided."""
    settings = get_settings()
    with patch.object(settings, "AUTH_ENABLED", True), \
         patch.object(settings, "API_KEYS", ["valid-enterprise-key"]):
        headers = {"X-API-Key": "invalid-garbage-key"}
        response = await async_client.get("/api/v1/documents", headers=headers)
        assert response.status_code == 401

        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "AUTHENTICATION_REQUIRED"
        assert "Invalid API key" in data["error"]["message"]


@pytest.mark.asyncio
async def test_api_auth_enabled_accepts_valid_header_key(async_client: AsyncClient):
    """Verify endpoint succeeds when valid X-API-Key is provided."""
    settings = get_settings()
    with patch.object(settings, "AUTH_ENABLED", True), \
         patch.object(settings, "API_KEYS", ["valid-enterprise-key"]):
        headers = {"X-API-Key": "valid-enterprise-key"}
        response = await async_client.get("/api/v1/documents", headers=headers)
        assert response.status_code == 200


@pytest.mark.asyncio
async def test_api_auth_enabled_accepts_bearer_token(async_client: AsyncClient):
    """Verify endpoint accepts standard Authorization Bearer header fallback."""
    settings = get_settings()
    with patch.object(settings, "AUTH_ENABLED", True), \
         patch.object(settings, "API_KEYS", ["valid-enterprise-key"]):
        headers = {"Authorization": "Bearer valid-enterprise-key"}
        response = await async_client.get("/api/v1/documents", headers=headers)
        assert response.status_code == 200
