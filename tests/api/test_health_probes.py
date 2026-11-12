"""API integration tests for system health probes, readiness, liveness, and service metadata."""

from unittest.mock import patch
import pytest
from httpx import AsyncClient


MOCK_HEALTHY_DB = {
    "status": "healthy",
    "latency_ms": 1.15,
    "database": "PostgreSQL",
    "pgvector_installed": True,
    "error": None,
}

MOCK_UNHEALTHY_DB = {
    "status": "unhealthy",
    "latency_ms": 0.0,
    "database": "PostgreSQL",
    "pgvector_installed": False,
    "error": "Connection refused",
}


@pytest.mark.asyncio
async def test_health_probe_returns_200_when_database_healthy(async_client: AsyncClient):
    """Verify GET /health returns 200 with full dependency diagnostics when DB is healthy."""
    with patch("app.api.v1.endpoints.health.check_db_health", return_value=MOCK_HEALTHY_DB):
        response = await async_client.get("/health")
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "healthy"
        assert data["database"]["status"] == "healthy"
        assert data["database"]["pgvector_installed"] is True
        assert data["database"]["database"] == "PostgreSQL"
        assert data["database"]["latency_ms"] == 1.15
        assert "services" in data
        assert data["services"]["api"] == "healthy"
        assert data["services"]["database"] == "healthy"
        assert "embeddings" in data["services"]
        assert "llm" in data["services"]


@pytest.mark.asyncio
async def test_health_probe_returns_503_when_database_unhealthy(async_client: AsyncClient):
    """Verify GET /health returns 503 degraded status when database check fails."""
    with patch("app.api.v1.endpoints.health.check_db_health", return_value=MOCK_UNHEALTHY_DB):
        response = await async_client.get("/health")
        assert response.status_code == 503

        data = response.json()
        assert data["status"] == "degraded"
        assert data["database"]["status"] == "unhealthy"
        assert data["database"]["error"] == "Connection refused"


@pytest.mark.asyncio
async def test_readiness_probe_returns_200_when_ready(async_client: AsyncClient):
    """Verify GET /ready returns 200 ready when critical dependencies are verified."""
    with patch("app.api.v1.endpoints.health.check_db_health", return_value=MOCK_HEALTHY_DB):
        response = await async_client.get("/ready")
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "ready"
        assert data["checks"]["database"] == "ok"
        assert data["checks"]["vector_store"] == "ok"
        assert "service" in data


@pytest.mark.asyncio
async def test_readiness_probe_returns_503_when_database_down(async_client: AsyncClient):
    """Verify GET /ready returns 503 not_ready when database dependency is unreachable."""
    with patch("app.api.v1.endpoints.health.check_db_health", return_value=MOCK_UNHEALTHY_DB):
        response = await async_client.get("/ready")
        assert response.status_code == 503

        data = response.json()
        assert data["status"] == "not_ready"
        assert data["checks"]["database"] == "error"
        assert data["checks"]["vector_store"] == "unavailable"


@pytest.mark.asyncio
async def test_liveness_probe_returns_200_and_uptime(async_client: AsyncClient):
    """Verify GET /live returns 200 alive with process uptime without touching downstream services."""
    response = await async_client.get("/live")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "alive"
    assert data["uptime_seconds"] >= 0.0
    assert "service" in data


@pytest.mark.asyncio
async def test_ping_probe_returns_200_and_correlation_headers(async_client: AsyncClient):
    """Verify GET /ping returns 200 pong and process latency headers."""
    response = await async_client.get("/ping")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "Enterprise RAG Knowledge Assistant" in data["app"]
    assert "X-Request-ID" in response.headers
    assert "X-Process-Time-Ms" in response.headers


@pytest.mark.asyncio
async def test_info_endpoint_returns_service_metadata(async_client: AsyncClient):
    """Verify GET /api/v1/info returns system versions, providers, and capabilities."""
    response = await async_client.get("/api/v1/info")
    assert response.status_code == 200

    data = response.json()
    assert "app_name" in data
    assert "version" in data
    assert "api_version" in data
    assert "environment" in data
    assert "embedding_model" in data
    assert "llm_provider" in data
    assert "features" in data
    assert data["features"]["hybrid_search"] is True
    assert data["features"]["cross_encoder_reranking"] is True
    assert data["features"]["evidence_verification"] is True


@pytest.mark.asyncio
async def test_root_endpoint_returns_metadata_index(async_client: AsyncClient):
    """Verify GET / returns API index and documentation endpoints."""
    response = await async_client.get("/")
    assert response.status_code == 200

    data = response.json()
    assert "app_name" in data
    assert "version" in data
    assert data["status"] == "online"
    assert "docs" in data
    assert "api_prefix" in data
    assert data["api_prefix"] == "/api/v1"


@pytest.mark.asyncio
async def test_health_probes_available_at_both_root_and_v1_prefixes(async_client: AsyncClient):
    """Verify health, ready, live, ping endpoints are accessible both at root and under /api/v1."""
    with patch("app.api.v1.endpoints.health.check_db_health", return_value=MOCK_HEALTHY_DB):
        root_health = await async_client.get("/health")
        v1_health = await async_client.get("/api/v1/health")
        assert root_health.status_code == 200
        assert v1_health.status_code == 200

        root_ready = await async_client.get("/ready")
        v1_ready = await async_client.get("/api/v1/ready")
        assert root_ready.status_code == 200
        assert v1_ready.status_code == 200

        root_live = await async_client.get("/live")
        v1_live = await async_client.get("/api/v1/live")
        assert root_live.status_code == 200
        assert v1_live.status_code == 200

        root_ping = await async_client.get("/ping")
        v1_ping = await async_client.get("/api/v1/ping")
        assert root_ping.status_code == 200
        assert v1_ping.status_code == 200
