"""API tests for hybrid retrieval endpoint combining vector and lexical search with RRF."""

from pathlib import Path
import uuid
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_hybrid_search_endpoint_success(async_client: AsyncClient, fixtures_dir: Path):
    """Verify POST /api/v1/search/hybrid returns fused results with provenance and telemetry."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("hybrid_api_test.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    payload = {
        "query": "Incident Management PagerDuty escalation",
        "top_k": 3,
        "candidate_k": 10,
        "rrf_k": 60,
    }
    search_resp = await async_client.post("/api/v1/search/hybrid", json=payload)
    assert search_resp.status_code == 200

    data = search_resp.json()
    assert data["query"] == "Incident Management PagerDuty escalation"
    assert data["total_results"] > 0
    assert len(data["results"]) <= 3
    assert data["latency_ms"] >= 0.0
    assert data["vector_latency_ms"] is not None and data["vector_latency_ms"] >= 0.0
    assert data["lexical_latency_ms"] is not None and data["lexical_latency_ms"] >= 0.0
    assert data["fusion_latency_ms"] is not None and data["fusion_latency_ms"] >= 0.0

    top_chunk = data["results"][0]
    assert "chunk_id" in top_chunk
    assert "document_id" in top_chunk
    assert top_chunk["document_id"] == doc_id
    assert "content" in top_chunk
    assert "text" in top_chunk
    assert top_chunk["content"] == top_chunk["text"]
    assert "score" in top_chunk
    assert "rrf_score" in top_chunk
    assert top_chunk["score"] == top_chunk["rrf_score"]
    assert top_chunk["score"] > 0.0
    assert "sources" in top_chunk
    assert isinstance(top_chunk["sources"], list)
    assert len(top_chunk["sources"]) >= 1

    # Verify no raw vector embeddings are leaked in the hybrid response
    raw_text = search_resp.text
    assert "embedding_1" not in raw_text
    assert "embedding" not in top_chunk


@pytest.mark.asyncio
async def test_hybrid_search_scoped_by_document_id(async_client: AsyncClient):
    """Verify document_id scoping restricts hybrid search results strictly to target document."""
    doc1_bytes = b"Kubernetes cluster deployment and microservice pod management guidelines."
    doc2_bytes = b"PostgreSQL database query optimization and pgvector index maintenance procedures."

    up1 = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("doc_k8s.txt", doc1_bytes, "text/plain")},
    )
    up2 = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("doc_pg.txt", doc2_bytes, "text/plain")},
    )
    assert up1.status_code == 201
    assert up2.status_code == 201

    doc1_id = up1.json()["document_id"]
    doc2_id = up2.json()["document_id"]

    # Scoped search targeting doc2 only
    payload = {
        "query": "database query optimization",
        "top_k": 5,
        "document_id": doc2_id,
    }
    resp = await async_client.post("/api/v1/search/hybrid", json=payload)
    assert resp.status_code == 200

    data = resp.json()
    assert data["total_results"] > 0
    for r in data["results"]:
        assert r["document_id"] == doc2_id
        assert r["document_id"] != doc1_id


@pytest.mark.asyncio
async def test_hybrid_search_query_validation(async_client: AsyncClient):
    """Verify empty or whitespace-only query payloads return 422 Unprocessable Entity."""
    # Empty query
    resp_empty = await async_client.post("/api/v1/search/hybrid", json={"query": ""})
    assert resp_empty.status_code == 422

    # Whitespace-only query
    resp_ws = await async_client.post("/api/v1/search/hybrid", json={"query": "    \n   "})
    assert resp_ws.status_code == 422


@pytest.mark.asyncio
async def test_hybrid_search_parameter_bounds_validation(async_client: AsyncClient):
    """Verify invalid top_k, candidate_k, and rrf_k trigger 422 validation errors."""
    # top_k < 1
    resp_k0 = await async_client.post(
        "/api/v1/search/hybrid", json={"query": "valid query", "top_k": 0}
    )
    assert resp_k0.status_code == 422

    # top_k > 100
    resp_k101 = await async_client.post(
        "/api/v1/search/hybrid", json={"query": "valid query", "top_k": 101}
    )
    assert resp_k101.status_code == 422

    # candidate_k < 1
    resp_cand0 = await async_client.post(
        "/api/v1/search/hybrid", json={"query": "valid query", "candidate_k": 0}
    )
    assert resp_cand0.status_code == 422

    # candidate_k > 100
    resp_cand101 = await async_client.post(
        "/api/v1/search/hybrid", json={"query": "valid query", "candidate_k": 101}
    )
    assert resp_cand101.status_code == 422

    # rrf_k < 1
    resp_rrf0 = await async_client.post(
        "/api/v1/search/hybrid", json={"query": "valid query", "rrf_k": 0}
    )
    assert resp_rrf0.status_code == 422


@pytest.mark.asyncio
async def test_hybrid_search_nonexistent_document_returns_empty(async_client: AsyncClient):
    """Verify searching for a non-existent document_id returns zero results cleanly."""
    payload = {
        "query": "any query terms",
        "top_k": 5,
        "document_id": str(uuid.uuid4()),
    }
    resp = await async_client.post("/api/v1/search/hybrid", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_results"] == 0
    assert data["results"] == []

