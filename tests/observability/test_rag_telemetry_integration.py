"""End-to-end integration tests verifying telemetry emission across RAG pipeline stages."""

from pathlib import Path
import pytest
from httpx import AsyncClient
from app.observability.metrics import metrics
from app.observability.tracing import trace_buffer


@pytest.mark.asyncio
async def test_rag_pipeline_telemetry_flow(async_client: AsyncClient, fixtures_dir: Path):
    """Verify that executing search and ask endpoints updates live metrics counters and histograms."""
    # Reset telemetry for clean test isolation
    metrics.reset()
    trace_buffer.clear()

    # 1. Ingest a document
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    upload_resp = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("telemetry_test.txt", txt_bytes, "text/plain")},
    )
    assert upload_resp.status_code == 201

    # 2. Vector search telemetry
    vec_resp = await async_client.post(
        "/api/v1/search/vector",
        json={"query": "PagerDuty escalation policy", "top_k": 3},
    )
    assert vec_resp.status_code == 200
    assert metrics.retrieval_requests_total.get({"strategy": "vector"}) >= 1.0

    # 3. Lexical search telemetry
    lex_resp = await async_client.post(
        "/api/v1/search/lexical",
        json={"query": "PagerDuty escalation policy", "top_k": 3},
    )
    assert lex_resp.status_code == 200
    assert metrics.retrieval_requests_total.get({"strategy": "lexical"}) >= 1.0

    # 4. Hybrid search telemetry
    hyb_resp = await async_client.post(
        "/api/v1/search/hybrid",
        json={"query": "PagerDuty escalation policy", "top_k": 3},
    )
    assert hyb_resp.status_code == 200
    assert metrics.retrieval_requests_total.get({"strategy": "hybrid"}) >= 1.0

    # 5. Reranked search telemetry
    rerank_resp = await async_client.post(
        "/api/v1/search/reranked",
        json={"query": "PagerDuty escalation policy", "top_k": 3},
    )
    assert rerank_resp.status_code == 200
    assert metrics.retrieval_requests_total.get({"strategy": "reranked"}) >= 1.0
    rerank_stats = metrics.reranking_duration_seconds.get_stats()
    assert rerank_stats["count"] >= 1

    # 6. Grounded ask telemetry
    ask_resp = await async_client.post(
        "/api/v1/ask",
        json={"query": "Who is on call for PagerDuty?", "top_k": 3},
    )
    assert ask_resp.status_code == 200
    gen_data = metrics.generation_requests_total.get_all()
    assert sum(v for _, v in gen_data) >= 1.0

    # 7. Check that request trace contains stage latencies
    req_id = ask_resp.headers.get("X-Request-ID")
    assert req_id is not None
    trace = trace_buffer.get_by_id(req_id)
    assert trace is not None
    assert "retrieval_ms" in trace["stage_latencies"]
    assert "generation_ms" in trace["stage_latencies"]
    assert trace["rag_metadata"]["sources_count"] >= 1


@pytest.mark.asyncio
async def test_zero_results_and_refusal_telemetry(async_client: AsyncClient):
    """Verify telemetry emission for zero-match queries and grounded refusals."""
    metrics.reset()

    # Query against empty DB / unmatched query
    resp = await async_client.post(
        "/api/v1/ask",
        json={"query": "Completely unrelated quantum astrophysics topic XYZ123", "top_k": 3},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["evidence_sufficient"] is False

    # Check zero results and refusals metrics
    assert metrics.refusals_total.get() >= 1.0
    assert metrics.retrieval_zero_results_total.get({"strategy": "reranked"}) >= 1.0
