"""API tests for grounded question answering endpoint POST /api/v1/ask."""

from pathlib import Path
import uuid
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_ask_endpoint_success(async_client: AsyncClient, fixtures_dir: Path):
    """Verify POST /api/v1/ask returns grounded answer with source metadata and telemetry."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("ask_api_test.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    payload = {
        "query": "Incident Management PagerDuty escalation",
        "top_k": 3,
        "candidate_k": 10,
    }
    resp = await async_client.post("/api/v1/ask", json=payload)
    assert resp.status_code == 200

    data = resp.json()
    assert data["query"] == "Incident Management PagerDuty escalation"
    assert "answer" in data
    assert len(data["answer"]) > 0
    assert data["evidence_sufficient"] is True
    assert "sources" in data
    assert len(data["sources"]) > 0
    assert data["provider"] == "mock"
    assert data["model"] is not None
    assert data["latency_ms"] >= 0.0
    assert data["retrieval_latency_ms"] is not None
    assert data["context_assembly_latency_ms"] is not None
    assert data["generation_latency_ms"] is not None

    top_source = data["sources"][0]
    assert top_source["source_id"] == "S1"
    assert top_source["document_id"] == doc_id
    assert "content" in top_source

    # Verify no raw vector embeddings are leaked in the ask endpoint response
    raw_text = resp.text
    assert "embedding_1" not in raw_text
    assert "embedding" not in top_source


@pytest.mark.asyncio
async def test_ask_endpoint_scoped_by_document_id(async_client: AsyncClient):
    """Verify document_id scoping restricts sources strictly to target document."""
    doc1_bytes = b"Kubernetes cluster operations and pod scaling procedures."
    doc2_bytes = b"PostgreSQL database query optimization and connection pooling guidelines."

    up1 = await async_client.post("/api/v1/documents/upload", files={"file": ("d1.txt", doc1_bytes, "text/plain")})
    up2 = await async_client.post("/api/v1/documents/upload", files={"file": ("d2.txt", doc2_bytes, "text/plain")})
    assert up1.status_code == 201
    assert up2.status_code == 201

    doc1_id = up1.json()["document_id"]
    doc2_id = up2.json()["document_id"]

    payload = {
        "query": "database connection pooling",
        "document_id": doc2_id,
        "top_k": 3,
    }
    resp = await async_client.post("/api/v1/ask", json=payload)
    assert resp.status_code == 200

    data = resp.json()
    assert data["evidence_sufficient"] is True
    for s in data["sources"]:
        assert s["document_id"] == doc2_id
        assert s["document_id"] != doc1_id


@pytest.mark.asyncio
async def test_ask_endpoint_validation_errors(async_client: AsyncClient):
    """Verify empty query and invalid parameter bounds return 422 Unprocessable Entity."""
    # Empty query
    resp_empty = await async_client.post("/api/v1/ask", json={"query": ""})
    assert resp_empty.status_code == 422

    # Whitespace-only query
    resp_ws = await async_client.post("/api/v1/ask", json={"query": "    \n\t  "})
    assert resp_ws.status_code == 422

    # top_k < 1
    resp_k0 = await async_client.post("/api/v1/ask", json={"query": "valid query", "top_k": 0})
    assert resp_k0.status_code == 422

    # candidate_k < 1
    resp_cand0 = await async_client.post("/api/v1/ask", json={"query": "valid query", "candidate_k": 0})
    assert resp_cand0.status_code == 422


@pytest.mark.asyncio
async def test_ask_endpoint_nonexistent_document_returns_refusal(async_client: AsyncClient):
    """Verify querying a non-existent document UUID returns refusal cleanly."""
    payload = {
        "query": "database setup",
        "document_id": str(uuid.uuid4()),
    }
    resp = await async_client.post("/api/v1/ask", json=payload)
    assert resp.status_code == 200

    data = resp.json()
    assert data["evidence_sufficient"] is False
    assert "don't have enough information" in data["answer"].lower()
    assert data["sources"] == []


@pytest.mark.asyncio
async def test_backward_compatibility_all_search_endpoints(async_client: AsyncClient, fixtures_dir: Path):
    """Verify all prior search endpoints continue to work without regression."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    upload_resp = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("sample_compat.txt", txt_bytes, "text/plain")},
    )
    assert upload_resp.status_code == 201

    payload = {"query": "Incident Management PagerDuty", "top_k": 2}

    # Verify vector endpoint
    r_vec = await async_client.post("/api/v1/search/vector", json=payload)
    assert r_vec.status_code == 200

    # Verify lexical endpoint
    r_lex = await async_client.post("/api/v1/search/lexical", json=payload)
    assert r_lex.status_code == 200

    # Verify hybrid endpoint
    r_hyb = await async_client.post("/api/v1/search/hybrid", json=payload)
    assert r_hyb.status_code == 200

    # Verify reranked endpoint
    r_rerank = await async_client.post("/api/v1/search/reranked", json=payload)
    assert r_rerank.status_code == 200

    # Verify default search endpoint
    r_def = await async_client.post("/api/v1/search", json=payload)
    assert r_def.status_code == 200

