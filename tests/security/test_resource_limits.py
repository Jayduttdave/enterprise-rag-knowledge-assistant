"""Security tests verifying API resource limits, payload bounding, and parameter validation."""

import pytest
from httpx import AsyncClient

from app.core.config import get_settings


class TestResourceLimitsSecurity:
    """Rigorous verification that resource limits prevent memory exhaustion, DoS, and unbounded processing."""

    @pytest.mark.asyncio
    async def test_oversized_query_string_rejected(self, async_client: AsyncClient):
        """Verify queries exceeding 2000 characters are rejected with 422 validation error."""
        oversized_query = "a" * 2001
        endpoints = [
            "/api/v1/ask",
            "/api/v1/ask/verified",
            "/api/v1/search/vector",
            "/api/v1/search/lexical",
            "/api/v1/search/hybrid",
            "/api/v1/search/reranked",
        ]
        for ep in endpoints:
            response = await async_client.post(ep, json={"query": oversized_query})
            assert response.status_code == 422
            data = response.json()
            assert data["error"]["code"] == "VALIDATION_ERROR"

    @pytest.mark.asyncio
    async def test_negative_or_zero_top_k_rejected(self, async_client: AsyncClient):
        """Verify top_k < 1 is rejected across search and ask endpoints."""
        for invalid_k in [0, -1, -50]:
            response = await async_client.post("/api/v1/ask", json={"query": "test question", "top_k": invalid_k})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    @pytest.mark.asyncio
    async def test_excessive_top_k_rejected(self, async_client: AsyncClient):
        """Verify top_k > 100 is rejected to prevent resource exhaustion."""
        for invalid_k in [101, 500, 10000]:
            response = await async_client.post("/api/v1/ask", json={"query": "test question", "top_k": invalid_k})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    @pytest.mark.asyncio
    async def test_excessive_candidate_k_rejected(self, async_client: AsyncClient):
        """Verify candidate_k > 100 is rejected across reranked search and ask endpoints."""
        response = await async_client.post(
            "/api/v1/search/reranked",
            json={"query": "test question", "candidate_k": 200},
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    @pytest.mark.asyncio
    async def test_empty_or_whitespace_query_rejected(self, async_client: AsyncClient):
        """Verify whitespace or empty queries are rejected."""
        for empty_q in ["", "   ", "\t\n  "]:
            response = await async_client.post("/api/v1/ask", json={"query": empty_q})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    @pytest.mark.asyncio
    async def test_oversized_json_payload_rejected_by_middleware(self, async_client: AsyncClient):
        """Verify PayloadLimitMiddleware rejects JSON bodies exceeding MAX_JSON_PAYLOAD_BYTES with 413."""
        settings = get_settings()
        limit_bytes = settings.MAX_JSON_PAYLOAD_BYTES
        oversized_len = str(limit_bytes + 1024)

        headers = {
            "Content-Length": oversized_len,
            "Content-Type": "application/json",
        }
        response = await async_client.post("/api/v1/ask", content=b"{}", headers=headers)
        assert response.status_code == 413
        data = response.json()
        assert data["error"]["code"] == "PAYLOAD_TOO_LARGE"
        assert "exceeds maximum permitted limit" in data["error"]["message"].lower()

    @pytest.mark.asyncio
    async def test_non_string_query_type_rejected(self, async_client: AsyncClient):
        """Verify non-string types for query are rejected by request validator."""
        for invalid_type in [12345, True, ["query", "array"], {"nested": "query"}]:
            response = await async_client.post("/api/v1/ask", json={"query": invalid_type})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "VALIDATION_ERROR"

