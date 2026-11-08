"""API tests for semantic vector search endpoints."""

from pathlib import Path
import uuid
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_search_vector_endpoint_success(async_client: AsyncClient, fixtures_dir: Path):
    """Verify POST /api/v1/search/vector returns ranked results with correct metadata."""
    # 1. Upload sample document
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("enterprise_search_test.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    # 2. Execute semantic search
    payload = {
        "query": "Enterprise RAG knowledge assistant architecture",
        "top_k": 3,
    }
    search_resp = await async_client.post("/api/v1/search/vector", json=payload)
    assert search_resp.status_code == 200

    data = search_resp.json()
    assert data["query"] == "Enterprise RAG knowledge assistant architecture"
    assert data["total_results"] > 0
    assert len(data["results"]) <= 3
    assert data["latency_ms"] >= 0.0
    assert data["query_embedding_latency_ms"] is not None
    assert data["database_latency_ms"] is not None

    top_chunk = data["results"][0]
    assert "chunk_id" in top_chunk
    assert "document_id" in top_chunk
    assert top_chunk["document_id"] == doc_id
    assert "content" in top_chunk
    assert "text" in top_chunk
    assert top_chunk["content"] == top_chunk["text"]
    assert "score" in top_chunk
    assert "distance" in top_chunk
    assert top_chunk["score"] <= 1.0
    assert top_chunk["distance"] >= 0.0

    # Verify no raw vector embeddings are leaked
    raw_text = search_resp.text
    assert "embedding_1" not in raw_text
    assert "0.00" not in str(top_chunk.get("embedding", ""))
    assert "embedding" not in top_chunk


@pytest.mark.asyncio
async def test_default_search_alias_endpoint(async_client: AsyncClient, fixtures_dir: Path):
    """Verify POST /api/v1/search acts as primary search endpoint."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("alias_search_test.txt", txt_bytes, "text/plain")}
    await async_client.post("/api/v1/documents/upload", files=files)

    payload = {"query": "system architecture", "top_k": 2}
    search_resp = await async_client.post("/api/v1/search", json=payload)
    assert search_resp.status_code == 200
    data = search_resp.json()
    assert data["query"] == "system architecture"
    assert len(data["results"]) <= 2


@pytest.mark.asyncio
async def test_search_scoped_by_document_id(async_client: AsyncClient, fixtures_dir: Path):
    """Verify document_id parameter scopes results to the specified document."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("scoped_search.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    doc_id = upload_resp.json()["document_id"]

    # Search with valid document_id
    payload = {
        "query": "architecture",
        "top_k": 5,
        "document_id": doc_id,
    }
    resp = await async_client.post("/api/v1/search/vector", json=payload)
    assert resp.status_code == 200
    for chunk in resp.json()["results"]:
        assert chunk["document_id"] == doc_id

    # Search with nonexistent document_id returns 0 results
    fake_id = str(uuid.uuid4())
    payload_fake = {
        "query": "architecture",
        "top_k": 5,
        "document_id": fake_id,
    }
    resp_fake = await async_client.post("/api/v1/search/vector", json=payload_fake)
    assert resp_fake.status_code == 200
    assert resp_fake.json()["total_results"] == 0


@pytest.mark.asyncio
async def test_search_empty_query_rejected(async_client: AsyncClient):
    """Verify empty or whitespace-only query is rejected."""
    # Empty string
    resp_empty = await async_client.post("/api/v1/search/vector", json={"query": "", "top_k": 5})
    assert resp_empty.status_code in (400, 422)

    # Whitespace only
    resp_ws = await async_client.post("/api/v1/search/vector", json={"query": "    \t\n  ", "top_k": 5})
    assert resp_ws.status_code in (400, 422)


@pytest.mark.asyncio
async def test_search_invalid_top_k_rejected(async_client: AsyncClient):
    """Verify top_k < 1 or > 100 is rejected by validation."""
    # top_k = 0
    resp_0 = await async_client.post("/api/v1/search/vector", json={"query": "test", "top_k": 0})
    assert resp_0.status_code == 422

    # top_k = -1
    resp_neg = await async_client.post("/api/v1/search/vector", json={"query": "test", "top_k": -1})
    assert resp_neg.status_code == 422

    # top_k = 150
    resp_high = await async_client.post("/api/v1/search/vector", json={"query": "test", "top_k": 150})
    assert resp_high.status_code == 422
