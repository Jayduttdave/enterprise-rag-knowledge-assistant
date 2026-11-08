"""API tests for health check and root endpoints."""

import pytest
from httpx import AsyncClient
from unittest.mock import patch


@pytest.mark.asyncio
async def test_ping_endpoint(async_client: AsyncClient):
    """Test lightweight ping endpoint."""
    response = await async_client.get("/ping")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "Enterprise RAG Knowledge Assistant" in data["app"]


@pytest.mark.asyncio
async def test_root_endpoint(async_client: AsyncClient):
    """Test root documentation and system metadata endpoint."""
    response = await async_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert data["docs"] == "/docs"
    assert data["api_prefix"] == "/api/v1"
    assert "X-Request-ID" in response.headers
    assert "X-Process-Time-Ms" in response.headers


@pytest.mark.asyncio
async def test_health_endpoint_healthy(async_client: AsyncClient):
    """Test health endpoint when database probe succeeds."""
    mock_db_health = {
        "status": "healthy",
        "latency_ms": 1.25,
        "database": "PostgreSQL",
        "pgvector_installed": True,
        "error": None,
    }

    with patch("app.api.v1.endpoints.health.check_db_health", return_value=mock_db_health):
        response = await async_client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["database"]["status"] == "healthy"
        assert data["database"]["pgvector_installed"] is True
        assert data["database"]["latency_ms"] == 1.25
        assert "api" in data["services"]


@pytest.mark.asyncio
async def test_health_endpoint_degraded_when_db_down(async_client: AsyncClient):
    """Test health endpoint when database probe fails returns 503 degraded status."""
    mock_db_health = {
        "status": "unhealthy",
        "latency_ms": 25.4,
        "database": "PostgreSQL",
        "pgvector_installed": False,
        "error": "Connection refused",
    }

    with patch("app.api.v1.endpoints.health.check_db_health", return_value=mock_db_health):
        response = await async_client.get("/health")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "degraded"
        assert data["database"]["status"] == "unhealthy"
        assert "Connection refused" in data["database"]["error"]


@pytest.mark.asyncio
async def test_api_v1_health_alias(async_client: AsyncClient):
    """Verify that /api/v1/health is also routed identically."""
    mock_db_health = {
        "status": "healthy",
        "latency_ms": 0.8,
        "database": "PostgreSQL",
        "pgvector_installed": True,
        "error": None,
    }

    with patch("app.api.v1.endpoints.health.check_db_health", return_value=mock_db_health):
        response = await async_client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

