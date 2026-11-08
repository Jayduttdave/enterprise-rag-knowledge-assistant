"""API tests for sparse lexical full-text search endpoint."""

from pathlib import Path
import uuid
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_lexical_search_endpoint_success(async_client: AsyncClient, fixtures_dir: Path):
    """Verify POST /api/v1/search/lexical returns ranked lexical matches."""
    # 1. Upload sample document
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("lexical_api_test.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    # 2. Execute lexical search
    payload = {
        "query": "Incident Management PagerDuty",
        "top_k": 3,
    }
    search_resp = await async_client.post("/api/v1/search/lexical", json=payload)
    assert search_resp.status_code == 200

    data = search_resp.json()
    assert data["query"] == "Incident Management PagerDuty"
    assert data["total_results"] > 0
    assert len(data["results"]) <= 3
    assert data["latency_ms"] >= 0.0
    assert data["database_latency_ms"] is not None

    top_chunk = data["results"][0]
    assert "chunk_id" in top_chunk
    assert "document_id" in top_chunk
    assert top_chunk["document_id"] == doc_id
    assert "content" in top_chunk
    assert "text" in top_chunk
    assert top_chunk["content"] == top_chunk["text"]
    assert "score" in top_chunk
    assert top_chunk["score"] >= 0.0

    # Verify no raw vector embeddings are leaked in the lexical endpoint
    raw_text = search_resp.text
    assert "embedding_1" not in raw_text
    assert "embedding" not in top_chunk


@pytest.mark.asyncio
async def test_lexical_search_exact_token_query(async_client: AsyncClient, fixtures_dir: Path):
    """Verify exact token search via API endpoint."""
    txt_bytes = b"Specialized equipment model XJ-9000-PRO encountered error ERR_SYSTEM_CORRUPT."
    files = {"file": ("exact_token_test.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_resp.status_code == 201

    payload = {"query": "XJ-9000-PRO", "top_k": 2}
    resp = await async_client.post("/api/v1/search/lexical", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_results"] == 1
    assert "XJ-9000-PRO" in data["results"][0]["content"]


@pytest.mark.asyncio
async def test_lexical_search_scoped_by_document_id(async_client: AsyncClient, fixtures_dir: Path):
    """Verify lexical search scoped by document_id."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("scoped_lexical.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    doc_id = upload_resp.json()["document_id"]

    payload = {
        "query": "outage",
        "top_k": 5,
        "document_id": doc_id,
    }
    resp = await async_client.post("/api/v1/search/lexical", json=payload)
    assert resp.status_code == 200
    assert resp.json()["total_results"] > 0
    for chunk in resp.json()["results"]:
        assert chunk["document_id"] == doc_id

    # Non-existent document ID returns empty results
    fake_id = str(uuid.uuid4())
    resp_fake = await async_client.post(
        "/api/v1/search/lexical", json={"query": "outage", "document_id": fake_id}
    )
    assert resp_fake.status_code == 200
    assert resp_fake.json()["total_results"] == 0


@pytest.mark.asyncio
async def test_lexical_search_empty_query_rejected(async_client: AsyncClient):
    """Verify empty or whitespace query is rejected with 400 or 422."""
    resp_empty = await async_client.post("/api/v1/search/lexical", json={"query": "", "top_k": 5})
    assert resp_empty.status_code in (400, 422)

    resp_ws = await async_client.post("/api/v1/search/lexical", json={"query": "   \n\t ", "top_k": 5})
    assert resp_ws.status_code in (400, 422)


@pytest.mark.asyncio
async def test_lexical_search_invalid_top_k_rejected(async_client: AsyncClient):
    """Verify invalid top_k is rejected by validation."""
    resp_0 = await async_client.post("/api/v1/search/lexical", json={"query": "test", "top_k": 0})
    assert resp_0.status_code == 422

    resp_high = await async_client.post("/api/v1/search/lexical", json={"query": "test", "top_k": 150})
    assert resp_high.status_code == 422
