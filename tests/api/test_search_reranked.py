"""API tests for two-stage hybrid retrieval and cross-encoder reranking endpoint."""

from pathlib import Path
import uuid
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_reranked_search_endpoint_success(async_client: AsyncClient, fixtures_dir: Path):
    """Verify POST /api/v1/search/reranked returns precision-ranked candidates with telemetry."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("rerank_api_test.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    payload = {
        "query": "Incident Management PagerDuty escalation",
        "top_k": 3,
        "candidate_k": 10,
    }
    search_resp = await async_client.post("/api/v1/search/reranked", json=payload)
    assert search_resp.status_code == 200

    data = search_resp.json()
    assert data["query"] == "Incident Management PagerDuty escalation"
    assert data["total_results"] > 0
    assert len(data["results"]) <= 3
    assert data["latency_ms"] >= 0.0
    assert data["hybrid_latency_ms"] is not None and data["hybrid_latency_ms"] >= 0.0
    assert data["reranker_latency_ms"] is not None and data["reranker_latency_ms"] >= 0.0
    assert data["candidate_count"] is not None and data["candidate_count"] > 0

    top_chunk = data["results"][0]
    assert "chunk_id" in top_chunk
    assert "document_id" in top_chunk
    assert top_chunk["document_id"] == doc_id
    assert "content" in top_chunk
    assert "text" in top_chunk
    assert top_chunk["content"] == top_chunk["text"]
    assert "score" in top_chunk
    assert "rerank_score" in top_chunk
    assert top_chunk["score"] == top_chunk["rerank_score"]
    assert "rrf_score" in top_chunk
    assert "sources" in top_chunk

    # Verify no raw vector embeddings leak in response
    raw_text = search_resp.text
    assert "embedding_1" not in raw_text
    assert "embedding" not in top_chunk


@pytest.mark.asyncio
async def test_reranked_search_scoped_by_document_id(async_client: AsyncClient):
    """Verify document_id scoping restricts reranked results strictly to designated document."""
    doc1_bytes = b"Kubernetes cluster architecture, ingress controllers, and pod scaling."
    doc2_bytes = b"PostgreSQL relational engine indexing, vacuuming, and connection pool scaling."

    up1 = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("k8s_doc.txt", doc1_bytes, "text/plain")},
    )
    up2 = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("pg_doc.txt", doc2_bytes, "text/plain")},
    )
    assert up1.status_code == 201
    assert up2.status_code == 201

    doc1_id = up1.json()["document_id"]
    doc2_id = up2.json()["document_id"]

    payload = {
        "query": "relational database indexing",
        "top_k": 3,
        "document_id": doc2_id,
    }
    resp = await async_client.post("/api/v1/search/reranked", json=payload)
    assert resp.status_code == 200

    data = resp.json()
    assert data["total_results"] > 0
    for r in data["results"]:
        assert r["document_id"] == doc2_id
        assert r["document_id"] != doc1_id


@pytest.mark.asyncio
async def test_reranked_search_query_validation(async_client: AsyncClient):
    """Verify empty or whitespace-only queries return 422 validation error."""
    resp_empty = await async_client.post("/api/v1/search/reranked", json={"query": ""})
    assert resp_empty.status_code == 422

    resp_ws = await async_client.post("/api/v1/search/reranked", json={"query": "   \n   "})
    assert resp_ws.status_code == 422


@pytest.mark.asyncio
async def test_reranked_search_parameter_bounds_validation(async_client: AsyncClient):
    """Verify invalid top_k and candidate_k bounds return 422 validation error."""
    resp_k0 = await async_client.post(
        "/api/v1/search/reranked", json={"query": "valid query", "top_k": 0}
    )
    assert resp_k0.status_code == 422

    resp_k101 = await async_client.post(
        "/api/v1/search/reranked", json={"query": "valid query", "top_k": 101}
    )
    assert resp_k101.status_code == 422

    resp_cand0 = await async_client.post(
        "/api/v1/search/reranked", json={"query": "valid query", "candidate_k": 0}
    )
    assert resp_cand0.status_code == 422

    resp_cand101 = await async_client.post(
        "/api/v1/search/reranked", json={"query": "valid query", "candidate_k": 101}
    )
    assert resp_cand101.status_code == 422


@pytest.mark.asyncio
async def test_backward_compatibility_existing_endpoints(async_client: AsyncClient, fixtures_dir: Path):
    """Verify Phase 4, 5, and 6 endpoints continue functioning without regression."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("compat_test.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_resp.status_code == 201

    query_payload = {"query": "Incident Management PagerDuty", "top_k": 2}

    # Vector endpoint
    resp_vec = await async_client.post("/api/v1/search/vector", json=query_payload)
    assert resp_vec.status_code == 200

    # Lexical endpoint
    resp_lex = await async_client.post("/api/v1/search/lexical", json=query_payload)
    assert resp_lex.status_code == 200

    # Hybrid endpoint
    resp_hyb = await async_client.post("/api/v1/search/hybrid", json=query_payload)
    assert resp_hyb.status_code == 200

    # Default search endpoint
    resp_def = await async_client.post("/api/v1/search", json=query_payload)
    assert resp_def.status_code == 200

