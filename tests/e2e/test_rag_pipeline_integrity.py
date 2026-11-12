"""End-to-End System Validation: RAG Pipeline Integrity (TEST 40).

Canonical full-stack regression test verifying every pipeline stage:
Upload document -> Chunk document -> Embed chunks -> Persist vectors ->
Query -> Vector retrieval -> Lexical retrieval -> RRF fusion ->
Cross-Encoder reranking -> Grounded generation -> Citation verification ->
Verified response.
"""

import uuid
from pathlib import Path
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Document, DocumentChunk


@pytest.mark.asyncio
async def test_canonical_rag_pipeline_end_to_end_integrity(
    async_client: AsyncClient,
    test_db: AsyncSession,
    fixtures_dir: Path,
):
    """TEST 40: Canonical full-stack verification of the entire RAG lifecycle."""
    # 1. Ingest factual policy document
    doc_path = fixtures_dir / "e2e" / "factual_policy.txt"
    assert doc_path.exists(), f"E2E fixture missing: {doc_path}"
    doc_bytes = doc_path.read_bytes()

    upload_resp = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("Northstar_Data_Retention_Policy.txt", doc_bytes, "text/plain")},
    )
    assert upload_resp.status_code == 201, f"Upload failed: {upload_resp.text}"
    upload_data = upload_resp.json()
    doc_id_str = upload_data["document_id"]
    assert doc_id_str is not None
    doc_id = uuid.UUID(doc_id_str)
    assert upload_data["status"] == "COMPLETED"
    assert upload_data["chunk_count"] > 0

    # 2. Verify database persistence (Document & DocumentChunk entities)
    doc_stmt = select(Document).where(Document.id == doc_id)
    doc_res = await test_db.execute(doc_stmt)
    doc_record = doc_res.scalar_one_or_none()
    assert doc_record is not None
    assert doc_record.filename == "Northstar_Data_Retention_Policy.txt"

    chunk_stmt = select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
    chunk_res = await test_db.execute(chunk_stmt)
    chunks = chunk_res.scalars().all()
    assert len(chunks) == upload_data["chunk_count"]
    for chunk in chunks:
        assert chunk.content is not None
        assert len(chunk.content.strip()) > 0
        assert chunk.embedding is not None

    query = "How long are customer financial transaction logs retained according to policy?"

    # 3. Verify Vector Retrieval Stage
    vector_resp = await async_client.post(
        "/api/v1/search/vector",
        json={"query": query, "top_k": 3},
    )
    assert vector_resp.status_code == 200
    v_data = vector_resp.json()
    assert v_data["query"] == query
    assert len(v_data["results"]) > 0
    assert any("seven (7) years" in r["content"] for r in v_data["results"])

    # 4. Verify Sparse Lexical Retrieval Stage (PostgreSQL full-text search)
    lexical_resp = await async_client.post(
        "/api/v1/search/lexical",
        json={"query": query, "top_k": 3},
    )
    assert lexical_resp.status_code == 200
    l_data = lexical_resp.json()
    assert l_data["query"] == query
    assert len(l_data["results"]) > 0

    # 5. Verify Hybrid Retrieval + RRF Fusion Stage
    hybrid_resp = await async_client.post(
        "/api/v1/search/hybrid",
        json={"query": query, "top_k": 5, "candidate_k": 10},
    )
    assert hybrid_resp.status_code == 200
    h_data = hybrid_resp.json()
    assert len(h_data["results"]) > 0
    # Check provenance sources
    first_hybrid = h_data["results"][0]
    assert "sources" in first_hybrid
    assert isinstance(first_hybrid["sources"], list)
    assert len(first_hybrid["sources"]) >= 1
    assert "rrf_score" in first_hybrid

    # 6. Verify Cross-Encoder Reranking Stage
    rerank_resp = await async_client.post(
        "/api/v1/search/reranked",
        json={"query": query, "top_k": 3, "candidate_k": 10},
    )
    assert rerank_resp.status_code == 200
    r_data = rerank_resp.json()
    assert len(r_data["results"]) > 0
    top_reranked = r_data["results"][0]
    assert "seven (7) years" in top_reranked["content"]

    # 7. Verify Grounded Generation & Citation Verification Stage
    ask_resp = await async_client.post(
        "/api/v1/ask/verified",
        json={
            "query": query,
            "top_k": 3,
            "candidate_k": 10,
            "verify": True,
        },
    )
    assert ask_resp.status_code == 200
    ask_data = ask_resp.json()
    assert ask_data["evidence_sufficient"] is True
    assert len(ask_data["sources"]) > 0
    assert "answer" in ask_data

    # Check verification block
    verification = ask_data.get("verification")
    assert verification is not None
    assert "status" in verification
    assert "citation_coverage" in verification
    assert "claims" in verification
    assert len(verification["claims"]) > 0
    assert "summary" in verification
    assert "invalid_citations" in verification
    assert "latency_ms" in verification
