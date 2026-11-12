"""API integration tests for security headers, CORS preflight, pagination contracts, and OpenAPI validation."""

import json
from pathlib import Path
from unittest.mock import patch
import pytest
from httpx import AsyncClient
from app.core.config import get_settings


@pytest.mark.asyncio
async def test_security_headers_injected_on_responses(async_client: AsyncClient):
    """Verify security headers middleware injects standard OWASP defensive headers."""
    response = await async_client.get("/ping")
    assert response.status_code == 200

    headers = response.headers
    assert headers.get("X-Content-Type-Options") == "nosniff"
    assert headers.get("X-Frame-Options") == "DENY"
    assert headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert headers.get("X-XSS-Protection") == "1; mode=block"
    assert "geolocation=()" in headers.get("Permissions-Policy", "")


@pytest.mark.asyncio
async def test_security_headers_disabled_when_configured(async_client: AsyncClient):
    """Verify security headers can be toggled off via settings."""
    settings = get_settings()
    with patch.object(settings, "SECURITY_HEADERS_ENABLED", False):
        response = await async_client.get("/ping")
        assert response.status_code == 200
        assert "X-Frame-Options" not in response.headers


@pytest.mark.asyncio
async def test_cors_preflight_headers(async_client: AsyncClient):
    """Verify CORS preflight OPTIONS request returns configured access control headers."""
    headers = {
        "Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type, X-Request-ID, X-API-Key",
    }
    response = await async_client.options("/api/v1/ask", headers=headers)
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") in ["*", "http://localhost:3000"]
    assert "POST" in response.headers.get("access-control-allow-methods", "")


@pytest.mark.asyncio
async def test_document_pagination_defaults_and_metadata(async_client: AsyncClient):
    """Verify document listing response contains complete pagination metadata."""
    response = await async_client.get("/api/v1/documents")
    assert response.status_code == 200

    data = response.json()
    assert "documents" in data
    assert "total_count" in data
    assert "skip" in data
    assert "limit" in data
    assert "page" in data
    assert "page_size" in data
    assert "has_more" in data
    assert data["skip"] == 0
    assert data["limit"] == 50
    assert data["page"] == 1
    assert data["page_size"] == len(data["documents"])
    assert isinstance(data["documents"], list)


@pytest.mark.asyncio
async def test_document_pagination_page_and_page_size_parameters(async_client: AsyncClient):
    """Verify page and page_size parameters are correctly mapped."""
    response = await async_client.get("/api/v1/documents?page=2&page_size=10")
    assert response.status_code == 200

    data = response.json()
    assert data["skip"] == 10
    assert data["limit"] == 10
    assert data["page"] == 2


@pytest.mark.asyncio
async def test_document_pagination_validation_bounds(async_client: AsyncClient):
    """Verify pagination query parameters enforce bounds via 422 VALIDATION_ERROR."""
    # Limit exceeding 100
    res_large = await async_client.get("/api/v1/documents?limit=200")
    assert res_large.status_code == 422
    assert res_large.json()["error"]["code"] == "VALIDATION_ERROR"

    # Negative skip
    res_neg_skip = await async_client.get("/api/v1/documents?skip=-1")
    assert res_neg_skip.status_code == 422
    assert res_neg_skip.json()["error"]["code"] == "VALIDATION_ERROR"

    # Page zero
    res_zero_page = await async_client.get("/api/v1/documents?page=0")
    assert res_zero_page.status_code == 422
    assert res_zero_page.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_evaluation_reports_list_and_detail(async_client: AsyncClient, tmp_path: Path):
    """Verify listing evaluation reports and fetching report contents."""
    reports_dir = Path("evaluation/reports")
    reports_dir.mkdir(parents=True, exist_ok=True)

    dummy_report = {
        "evaluation_id": "eval-test-123",
        "dataset_version": "v1",
        "metrics": {"ndcg_at_k": 0.85},
    }
    test_file = reports_dir / "test_eval_report.json"
    test_file.write_text(json.dumps(dummy_report), encoding="utf-8")

    try:
        # List reports
        res_list = await async_client.get("/api/v1/evaluation/reports")
        assert res_list.status_code == 200
        reports = res_list.json()
        assert isinstance(reports, list)
        assert "test_eval_report.json" in reports

        # Get report detail
        res_detail = await async_client.get("/api/v1/evaluation/reports/test_eval_report.json")
        assert res_detail.status_code == 200
        payload = res_detail.json()
        assert payload["evaluation_id"] == "eval-test-123"
        assert payload["metrics"]["ndcg_at_k"] == 0.85

    finally:
        if test_file.exists():
            test_file.unlink()


@pytest.mark.asyncio
async def test_evaluation_report_path_traversal_prevention(async_client: AsyncClient):
    """Verify path traversal attempts in report retrieval are safely rejected with 404."""
    response = await async_client.get("/api/v1/evaluation/reports/../../pyproject.toml")
    assert response.status_code == 404
    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "NOT_FOUND"


@pytest.mark.asyncio
async def test_openapi_schema_contains_all_phase_11_endpoints(async_client: AsyncClient):
    """Verify OpenAPI 3.x schema contains complete documentation of endpoints and models."""
    response = await async_client.get("/openapi.json")
    assert response.status_code == 200

    schema = response.json()
    assert "openapi" in schema
    assert schema["openapi"].startswith("3.")
    assert "paths" in schema

    paths = schema["paths"]
    # Verify core Phase 11 endpoints
    expected_routes = [
        "/api/v1/documents",
        "/api/v1/search",
        "/api/v1/search/vector",
        "/api/v1/search/lexical",
        "/api/v1/search/hybrid",
        "/api/v1/search/reranked",
        "/api/v1/ask",
        "/api/v1/ask/verified",
        "/api/v1/evaluation/run",
        "/api/v1/evaluation/reports",
        "/health",
        "/ready",
        "/live",
        "/ping",
        "/api/v1/info",
    ]
    for route in expected_routes:
        assert route in paths, f"Route '{route}' missing from OpenAPI schema"
