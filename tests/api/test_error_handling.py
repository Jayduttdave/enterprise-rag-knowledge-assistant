"""API integration tests verifying structured error schemas, HTTP status codes, and exception sanitization."""

import asyncio
from pathlib import Path
from unittest.mock import patch
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from app.core.errors import (
    AppException,
    DatabaseConnectionError,
    DocumentExtractionError,
    DocumentNotFoundError,
    DocumentTooLargeError,
    DuplicateDocumentError,
    LLMProviderUnavailableError,
    PayloadTooLargeError,
    QueryValidationError,
    RateLimitExceededError,
    RequestTimeoutError,
    UnsupportedFileTypeError,
)
from app.main import app


@pytest.mark.asyncio
async def test_error_schema_structure_404_not_found(async_client: AsyncClient):
    """Verify 404 error conforms to structured error contract with request_id meta."""
    nonexistent_id = uuid.uuid4()
    response = await async_client.get(f"/api/v1/documents/{nonexistent_id}")
    assert response.status_code == 404

    data = response.json()
    assert data["success"] is False
    assert "error" in data
    assert data["error"]["code"] == "NOT_FOUND"
    assert "not found" in data["error"]["message"].lower()
    assert "document_id" in data["error"]["details"]
    assert "meta" in data
    assert "request_id" in data["meta"]
    assert response.headers["X-Request-ID"] == data["meta"]["request_id"]


@pytest.mark.asyncio
async def test_error_schema_structure_409_conflict(async_client: AsyncClient, fixtures_dir: Path):
    """Verify 409 duplicate conflict error contains CONFLICT code and file details."""
    pdf_bytes = (fixtures_dir / "sample.pdf").read_bytes()
    files = {"file": ("error_test_dup.pdf", pdf_bytes, "application/pdf")}

    # Upload first copy
    res1 = await async_client.post("/api/v1/documents", files=files)
    assert res1.status_code == 201

    # Upload second copy -> 409 Conflict
    files2 = {"file": ("error_test_dup_rename.pdf", pdf_bytes, "application/pdf")}
    res2 = await async_client.post("/api/v1/documents", files=files2)
    assert res2.status_code == 409

    data = res2.json()
    assert data["success"] is False
    assert data["error"]["code"] == "CONFLICT"
    assert "already exists" in data["error"]["message"].lower()
    assert "file_hash" in data["error"]["details"]
    assert "request_id" in data["meta"]


@pytest.mark.asyncio
async def test_error_schema_structure_422_validation_error(async_client: AsyncClient):
    """Verify 422 request validation errors return structured error response with field diagnostics."""
    # Send empty payload to /api/v1/ask
    response = await async_client.post("/api/v1/ask", json={})
    assert response.status_code == 422

    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "VALIDATION_ERROR"
    assert "validation_errors" in data["error"]["details"]
    errors = data["error"]["details"]["validation_errors"]
    assert isinstance(errors, list)
    assert len(errors) > 0
    assert any("query" in err["field"] for err in errors)
    assert data["meta"]["request_id"] is not None


@pytest.mark.asyncio
async def test_error_schema_structure_415_unsupported_media_type(async_client: AsyncClient):
    """Verify unsupported file uploads return 415 with UNSUPPORTED_MEDIA_TYPE code."""
    fake_exe = b"MZ\x90\x00\x03\x00\x00\x00"
    files = {"file": ("malicious.exe", fake_exe, "application/octet-stream")}

    response = await async_client.post("/api/v1/documents", files=files)
    assert response.status_code == 415

    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"
    assert "extension" in data["error"]["details"]
    assert data["error"]["details"]["extension"] == "exe"


@pytest.mark.asyncio
async def test_error_schema_structure_413_payload_too_large(async_client: AsyncClient):
    """Verify oversized non-multipart requests return 413 with PAYLOAD_TOO_LARGE code."""
    # Send request with content-length exceeding 2 MB
    headers = {"Content-Length": "3000000", "Content-Type": "application/json"}
    response = await async_client.post("/api/v1/ask", content=b"{}", headers=headers)
    assert response.status_code == 413

    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert "exceeds maximum permitted limit" in data["error"]["message"].lower()


@pytest.mark.asyncio
async def test_error_schema_structure_500_unhandled_exception_sanitizes_stack_trace():
    """Verify unhandled 500 exceptions return safe message and NEVER leak internal stack traces."""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with patch("app.services.retrieval.vector.VectorRetriever.search", side_effect=RuntimeError("Secret database crash info: 0x80040154")):
            response = await client.post("/api/v1/search/vector", json={"query": "test query"})
            assert response.status_code == 500

            data = response.json()
            assert data["success"] is False
            assert data["error"]["code"] == "INTERNAL_ERROR"
            assert "unexpected server error occurred" in data["error"]["message"].lower()
            # Ensure raw exception text and tracebacks are never exposed to clients
            assert "0x80040154" not in response.text
            assert "Traceback" not in response.text
            assert "Secret" not in response.text


@pytest.mark.asyncio
async def test_error_schema_structure_503_service_unavailable(async_client: AsyncClient):
    """Verify downstream service outages return 503 with SERVICE_UNAVAILABLE code."""
    with patch("app.services.generation.rag.RAGGenerator.answer", side_effect=LLMProviderUnavailableError(provider="ollama")):
        response = await async_client.post("/api/v1/ask", json={"query": "test question"})
        assert response.status_code == 503

        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert "unavailable" in data["error"]["message"].lower()
        assert data["error"]["details"]["provider"] == "ollama"


@pytest.mark.asyncio
async def test_error_schema_structure_504_gateway_timeout(async_client: AsyncClient):
    """Verify operations that time out return 504 with GATEWAY_TIMEOUT code."""
    with patch("app.services.generation.rag.RAGGenerator.answer", side_effect=asyncio.TimeoutError()):
        response = await async_client.post("/api/v1/ask", json={"query": "test question"})
        assert response.status_code == 504

        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "GATEWAY_TIMEOUT"
        assert "timed out" in data["error"]["message"].lower()
