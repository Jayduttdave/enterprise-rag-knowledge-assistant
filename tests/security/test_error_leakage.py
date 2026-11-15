"""Security tests verifying error message sanitization, stack trace concealment, and header injection safety."""

from unittest.mock import patch
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


class TestErrorLeakageSecurity:
    """Rigorous verification that error responses never leak backend internals or credentials."""

    @pytest.mark.asyncio
    async def test_unhandled_server_exception_conceals_internals(self):
        """Verify that an unhandled 500 error returns a sanitized generic message without leaking paths or traces."""
        hostile_exception_message = (
            "CRITICAL DATABASE ERROR: Failed to connect to postgresql://admin:SuperSecretPass123@prod-db.internal:5432/rag. "
            "Stack trace: in file /var/www/internal/secrets/crypto.py at line 142."
        )

        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.api.v1.endpoints.ask.RAGGenerator.answer", side_effect=RuntimeError(hostile_exception_message)):
                response = await client.post(
                    "/api/v1/ask",
                    json={"query": "Test query triggering server error"},
                )

            assert response.status_code == 500
            data = response.json()

            # Verify structured error schema
            assert data["success"] is False
            assert "error" in data
            assert data["error"]["code"] == "INTERNAL_ERROR"

            # Verify sanitized generic message
            assert "An unexpected server error occurred" in data["error"]["message"]

            # CRITICAL ASSERTIONS: Ensure internal secrets and paths were NOT leaked
            raw_response_text = response.text
            assert "SuperSecretPass123" not in raw_response_text
            assert "prod-db.internal" not in raw_response_text
            assert "/var/www/internal" not in raw_response_text
            assert "crypto.py" not in raw_response_text
            assert "Traceback" not in raw_response_text

            # Verify request correlation ID is present in response and header
            assert "meta" in data
            assert "request_id" in data["meta"]
            assert response.headers["X-Request-ID"] == data["meta"]["request_id"]

    @pytest.mark.asyncio
    async def test_validation_error_structure_and_sanitization(self, async_client: AsyncClient):
        """Verify that validation errors (422) provide field-level context without system internals."""
        # Send invalid payload with negative top_k and empty query
        response = await async_client.post(
            "/api/v1/ask",
            json={"query": "", "top_k": -10},
        )
        assert response.status_code == 422
        data = response.json()

        assert data["success"] is False
        assert data["error"]["code"] == "VALIDATION_ERROR"
        assert "validation_errors" in data["error"]["details"]
        errors = data["error"]["details"]["validation_errors"]
        assert len(errors) >= 1

        # Assert no stack trace or internal python modules in response
        assert "Traceback" not in response.text
        assert "pydantic_core" not in response.text

    @pytest.mark.asyncio
    async def test_security_headers_present_on_error_responses(self, async_client: AsyncClient):
        """Verify security headers are consistently injected even on error status codes."""
        # 404 response
        res_404 = await async_client.get(f"/api/v1/documents/{uuid.uuid4()}")
        assert res_404.status_code == 404
        assert res_404.headers.get("X-Content-Type-Options") == "nosniff"
        assert res_404.headers.get("X-Frame-Options") == "DENY"

        # 422 response
        res_422 = await async_client.post("/api/v1/search/vector", json={"query": ""})
        assert res_422.status_code == 422
        assert res_422.headers.get("X-Content-Type-Options") == "nosniff"
        assert res_422.headers.get("X-Frame-Options") == "DENY"

