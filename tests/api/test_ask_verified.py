"""API integration tests for POST /api/v1/ask/verified and backward compatibility."""

from pathlib import Path
import uuid
import pytest
from httpx import AsyncClient


@pytest.fixture
async def verified_doc_id(async_client: AsyncClient, fixtures_dir: Path) -> str:
    """Upload sample fixture document to establish realistic database state."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("verified_api_sample.txt", txt_bytes, "text/plain")}
    upload_resp = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_resp.status_code == 201
    return upload_resp.json()["document_id"]


@pytest.mark.asyncio
async def test_ask_endpoint_backward_compatibility(async_client: AsyncClient, verified_doc_id: str):
    """Verify original POST /api/v1/ask endpoint remains completely operational."""
    payload = {
        "query": "Incident Management PagerDuty escalation protocol",
        "top_k": 3,
        "candidate_k": 10,
    }
    response = await async_client.post("/api/v1/ask", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["query"] == payload["query"]
    assert "answer" in data
    assert data["evidence_sufficient"] is True
    assert len(data["sources"]) > 0
    assert "verification" not in data  # Phase 8 schema unchanged


@pytest.mark.asyncio
async def test_ask_verified_endpoint_success(async_client: AsyncClient, verified_doc_id: str):
    """Verify POST /api/v1/ask/verified returns grounded answer with independent verification."""
    payload = {
        "query": "Incident Management PagerDuty escalation protocol",
        "top_k": 3,
        "candidate_k": 10,
        "verify": True,
    }
    response = await async_client.post("/api/v1/ask/verified", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["query"] == payload["query"]
    assert "answer" in data
    assert data["evidence_sufficient"] is True
    assert "verification" in data
    v = data["verification"]
    assert v is not None
    assert v["status"] in ["verified", "partially_verified", "unverified", "contradicted"]
    assert 0.0 <= v["citation_coverage"] <= 1.0
    assert "claims" in v
    assert "summary" in v
    assert v["summary"]["total_claims"] == len(v["claims"])
    assert "latency_ms" in v
    assert "verification_latency_ms" in data

    # Verify no raw embeddings leaked
    raw_text = response.text
    assert "embedding_1" not in raw_text


@pytest.mark.asyncio
async def test_ask_verified_endpoint_verify_false(async_client: AsyncClient, verified_doc_id: str):
    """Verify POST /api/v1/ask/verified with verify=false omits verification report."""
    payload = {
        "query": "Incident Management PagerDuty escalation protocol",
        "top_k": 3,
        "candidate_k": 10,
        "verify": False,
    }
    response = await async_client.post("/api/v1/ask/verified", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["verification"] is None
    assert data["verification_latency_ms"] == 0.0


@pytest.mark.asyncio
async def test_ask_verified_question_alias_supported(async_client: AsyncClient, verified_doc_id: str):
    """Verify 'question' field alias works transparently alongside 'query'."""
    payload = {
        "question": "What is the PagerDuty protocol for SEV-1 outages?",
        "top_k": 2,
    }
    response = await async_client.post("/api/v1/ask/verified", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == payload["question"]
    assert data["verification"] is not None


@pytest.mark.asyncio
async def test_ask_verified_zero_evidence_refusal(async_client: AsyncClient, verified_doc_id: str):
    """Verify nonexistent document scope returns refusal and unverifiable verification result."""
    payload = {
        "query": "What is the protocol for SEV-1 outages?",
        "document_id": str(uuid.uuid4()),  # Nonexistent
        "verify": True,
    }
    response = await async_client.post("/api/v1/ask/verified", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["evidence_sufficient"] is False
    assert data["sources"] == []
    assert data["verification"] is not None
    assert data["verification"]["status"] == "unverifiable"
    assert data["verification"]["citation_coverage"] == 0.0
    assert data["verification"]["claims"] == []


@pytest.mark.asyncio
async def test_ask_verified_empty_query_validation(async_client: AsyncClient):
    """Verify empty query triggers 422 Unprocessable Entity."""
    payload = {"query": "   "}
    response = await async_client.post("/api/v1/ask/verified", json=payload)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_preceding_search_endpoints_remain_functional(async_client: AsyncClient, verified_doc_id: str):
    """Verify backward compatibility across all 5 prior search endpoints."""
    endpoints = [
        "/api/v1/search",
        "/api/v1/search/vector",
        "/api/v1/search/lexical",
        "/api/v1/search/hybrid",
        "/api/v1/search/reranked",
    ]
    payload = {"query": "PagerDuty escalation", "top_k": 2}

    for ep in endpoints:
        resp = await async_client.post(ep, json=payload)
        assert resp.status_code == 200, f"Endpoint {ep} failed with {resp.status_code}: {resp.text}"
        data = resp.json()
        assert "results" in data
