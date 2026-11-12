"""API Contract and Error Protocol Validation.

Covers:
- TEST 21: Consistent structured error format across failure scenarios
- TEST 25: API Contract validation against live OpenAPI documentation
"""

import pytest
from httpx import AsyncClient


# ==============================================================================
# TEST 21: Structured Error Format Across Status Codes
# ==============================================================================
@pytest.mark.asyncio
async def test_21_consistent_structured_error_responses(async_client: AsyncClient):
    """TEST 21: Ensure all failure paths return standard structured error envelope."""
    # 404 Not Found
    r_404 = await async_client.get("/api/v1/documents/00000000-0000-0000-0000-000000000000")
    assert r_404.status_code == 404
    data_404 = r_404.json()
    assert "error" in data_404
    assert "code" in data_404["error"]
    assert "message" in data_404["error"]
    assert "meta" in data_404

    # 422 Unprocessable Entity
    r_422 = await async_client.post("/api/v1/search/vector", json={"query": ""})  # empty query
    assert r_422.status_code == 422
    data_422 = r_422.json()
    assert "error" in data_422 or "detail" in data_422

    # Verify no raw HTML or internal unhandled python crash
    assert "Traceback (most recent call last)" not in r_404.text
    assert "Traceback (most recent call last)" not in r_422.text


# ==============================================================================
# TEST 25: OpenAPI Contract Validation
# ==============================================================================
@pytest.mark.asyncio
async def test_25_openapi_contract_validation(async_client: AsyncClient):
    """TEST 25: Verify OpenAPI specification covers all documented endpoints and schemas."""
    resp = await async_client.get("/openapi.json")
    assert resp.status_code == 200
    spec = resp.json()

    assert "paths" in spec
    paths = spec["paths"]

    # Verify all production endpoints exist in spec
    expected_paths = [
        "/api/v1/search",
        "/api/v1/search/vector",
        "/api/v1/search/lexical",
        "/api/v1/search/hybrid",
        "/api/v1/search/reranked",
        "/api/v1/ask",
        "/api/v1/ask/verified",
        "/api/v1/documents",
        "/api/v1/info",
        "/health",
        "/ready",
        "/live",
    ]

    for p in expected_paths:
        assert p in paths, f"Expected endpoint {p} missing from OpenAPI schema!"

    # Verify schema components
    assert "components" in spec
    assert "schemas" in spec["components"]
    schemas = spec["components"]["schemas"]

    assert "AskResponse" in schemas
    assert "VectorSearchResponse" in schemas
    assert "DocumentListResponse" in schemas
    assert "HealthCheckResponse" in schemas
