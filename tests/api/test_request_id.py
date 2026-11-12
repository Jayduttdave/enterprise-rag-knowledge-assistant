"""API tests for request correlation ID lifecycle, validation, and tracing headers."""

import uuid
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_request_id_generated_when_omitted(async_client: AsyncClient):
    """Verify server generates a valid UUID4 request ID when client omits X-Request-ID header."""
    response = await async_client.get("/ping")
    assert response.status_code == 200
    assert "X-Request-ID" in response.headers

    req_id = response.headers["X-Request-ID"]
    # Verify it is a valid UUID
    parsed = uuid.UUID(req_id)
    assert parsed.version == 4
    assert "X-Process-Time-Ms" in response.headers
    assert float(response.headers["X-Process-Time-Ms"]) >= 0.0


@pytest.mark.asyncio
async def test_request_id_preserved_when_valid(async_client: AsyncClient):
    """Verify server preserves valid client-supplied X-Request-ID header."""
    custom_id = "client-trace-abc-123_456"
    headers = {"X-Request-ID": custom_id}

    response = await async_client.get("/ping", headers=headers)
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == custom_id


@pytest.mark.asyncio
async def test_request_id_normalized_when_malformed_or_dangerous(async_client: AsyncClient):
    """Verify server safely sanitizes/replaces malformed or injection-prone request IDs with a UUID."""
    malicious_ids = [
        "bad\r\nHeader-Injection: true",
        "../../path/traversal",
        "<script>alert(1)</script>",
        "a" * 200,  # Oversized ID
    ]

    for bad_id in malicious_ids:
        response = await async_client.get("/ping", headers={"X-Request-ID": bad_id})
        assert response.status_code == 200
        result_id = response.headers["X-Request-ID"]
        # Must not reflect raw malicious payload
        assert result_id != bad_id
        # Must be valid UUID
        parsed = uuid.UUID(result_id)
        assert parsed.version == 4


@pytest.mark.asyncio
async def test_request_id_included_in_error_response_meta(async_client: AsyncClient):
    """Verify correlation ID is included in structured error response meta."""
    custom_id = "test-error-req-999"
    headers = {"X-Request-ID": custom_id}

    # Request nonexistent document
    response = await async_client.get(f"/api/v1/documents/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404
    assert response.headers["X-Request-ID"] == custom_id

    data = response.json()
    assert "meta" in data
    assert data["meta"]["request_id"] == custom_id
