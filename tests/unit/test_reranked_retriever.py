"""Unit tests for RerankedRetriever two-stage orchestration, input validation, and telemetry."""

from unittest.mock import AsyncMock, MagicMock
import uuid
import pytest
from app.core.errors import QueryValidationError
from app.schemas.retrieval import (
    HybridSearchResponse,
    HybridSearchResult,
    RerankedSearchResult,
)
from app.services.retrieval.reranked import RerankedRetriever


def make_hybrid_candidate(chunk_id: uuid.UUID, doc_id: uuid.UUID, content: str, idx: int = 0) -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="doc.txt",
        content=content,
        page_number=1,
        chunk_index=idx,
        token_count=10,
        score=0.03,
        rrf_score=0.03,
        vector_rank=1,
        lexical_rank=1,
        vector_score=0.9,
        lexical_score=0.5,
        sources=["vector", "lexical"],
    )


@pytest.fixture
def mock_db():
    session = AsyncMock()
    mock_bind = MagicMock()
    mock_bind.dialect.name = "sqlite"
    session.get_bind = MagicMock(return_value=mock_bind)
    return session


@pytest.fixture
def mock_hybrid_retriever():
    return AsyncMock()


@pytest.fixture
def mock_reranker():
    reranker = AsyncMock()
    reranker.model_name = "test-reranker"
    return reranker


@pytest.fixture
def retriever(mock_db, mock_hybrid_retriever, mock_reranker):
    return RerankedRetriever(
        db=mock_db,
        hybrid_retriever=mock_hybrid_retriever,
        reranker=mock_reranker,
        default_top_k=5,
        default_candidate_k=20,
    )


# ==============================================================================
# 1. Validation Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_empty_query_raises_validation_error(retriever):
    with pytest.raises(QueryValidationError) as exc:
        await retriever.search("")
    assert "cannot be empty" in str(exc.value)

    with pytest.raises(QueryValidationError) as exc_ws:
        await retriever.search("   \n\t ")
    assert "cannot be empty" in str(exc_ws.value)


@pytest.mark.asyncio
async def test_non_string_query_raises_validation_error(retriever):
    with pytest.raises(QueryValidationError) as exc:
        await retriever.search(12345)  # type: ignore
    assert "must be a string" in str(exc.value)


@pytest.mark.asyncio
async def test_excessive_length_query_raises_validation_error(retriever):
    with pytest.raises(QueryValidationError) as exc:
        await retriever.search("word " * 501)
    assert "exceeds maximum length" in str(exc.value)


@pytest.mark.asyncio
async def test_invalid_top_k_raises_validation_error(retriever):
    with pytest.raises(QueryValidationError) as exc_0:
        await retriever.search("valid query", top_k=0)
    assert "top_k must be an integer >= 1" in str(exc_0.value)

    with pytest.raises(QueryValidationError) as exc_101:
        await retriever.search("valid query", top_k=101)
    assert "top_k cannot exceed maximum limit of 100" in str(exc_101.value)


@pytest.mark.asyncio
async def test_invalid_candidate_k_raises_validation_error(retriever):
    with pytest.raises(QueryValidationError) as exc_0:
        await retriever.search("valid query", candidate_k=0)
    assert "candidate_k must be an integer >= 1" in str(exc_0.value)

    with pytest.raises(QueryValidationError) as exc_101:
        await retriever.search("valid query", candidate_k=101)
    assert "candidate_k cannot exceed maximum limit of 100" in str(exc_101.value)


# ==============================================================================
# 2. Pipeline Orchestration Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_two_stage_orchestration_flow(retriever, mock_hybrid_retriever, mock_reranker):
    """
    Verify:
    1. Hybrid search is invoked for candidate_k items.
    2. Reranker is invoked with candidate chunks.
    3. Results are packaged into RerankedSearchResponse with timings.
    """
    doc_id = uuid.uuid4()
    c1_id = uuid.uuid4()
    c2_id = uuid.uuid4()

    cands = [
        make_hybrid_candidate(c1_id, doc_id, "Chunk 1", idx=0),
        make_hybrid_candidate(c2_id, doc_id, "Chunk 2", idx=1),
    ]

    mock_hybrid_retriever.search.return_value = HybridSearchResponse(
        query="test query",
        total_results=2,
        results=cands,
        latency_ms=10.0,
        vector_latency_ms=6.0,
        lexical_latency_ms=4.0,
        fusion_latency_ms=0.2,
    )

    reranked_cands = [
        RerankedSearchResult(
            chunk_id=c2_id,
            document_id=doc_id,
            document_filename="doc.txt",
            content="Chunk 2",
            chunk_index=1,
            score=4.5,
            rerank_score=4.5,
            rrf_score=0.03,
            sources=["vector", "lexical"],
        ),
        RerankedSearchResult(
            chunk_id=c1_id,
            document_id=doc_id,
            document_filename="doc.txt",
            content="Chunk 1",
            chunk_index=0,
            score=1.2,
            rerank_score=1.2,
            rrf_score=0.03,
            sources=["vector", "lexical"],
        ),
    ]

    mock_reranker.rerank.return_value = reranked_cands

    response = await retriever.search(query="test query", top_k=2, candidate_k=10)

    # 1. Verify hybrid search called with candidate_k
    mock_hybrid_retriever.search.assert_called_once_with(
        query="test query",
        top_k=10,
        candidate_k=10,
        document_id=None,
        rrf_k=None,
    )

    # 2. Verify reranker called with hybrid candidates
    mock_reranker.rerank.assert_called_once_with(
        query="test query",
        candidates=cands,
        top_k=2,
    )

    # 3. Verify response fields
    assert response.total_results == 2
    assert response.results[0].chunk_id == c2_id
    assert response.results[0].rerank_score == 4.5
    assert response.results[1].chunk_id == c1_id
    assert response.results[1].rerank_score == 1.2
    assert response.candidate_count == 2
    assert response.hybrid_latency_ms >= 0.0
    assert response.reranker_latency_ms >= 0.0
    assert response.latency_ms >= 0.0


@pytest.mark.asyncio
async def test_empty_hybrid_results_bypasses_reranker(
    retriever, mock_hybrid_retriever, mock_reranker
):
    """When hybrid search returns 0 candidates, reranker should not be called."""
    mock_hybrid_retriever.search.return_value = HybridSearchResponse(
        query="test query",
        total_results=0,
        results=[],
        latency_ms=2.0,
    )

    response = await retriever.search(query="test query")

    assert response.total_results == 0
    assert response.results == []
    assert response.candidate_count == 0
    mock_reranker.rerank.assert_not_called()


@pytest.mark.asyncio
async def test_candidate_k_auto_promotion(retriever, mock_hybrid_retriever, mock_reranker):
    """If top_k=25 and candidate_k=10, candidate_k is promoted to 25."""
    mock_hybrid_retriever.search.return_value = HybridSearchResponse(
        query="test query", total_results=0, results=[], latency_ms=1.0
    )

    await retriever.search("test query", top_k=25, candidate_k=10)

    mock_hybrid_retriever.search.assert_called_once_with(
        query="test query",
        top_k=25,
        candidate_k=25,
        document_id=None,
        rrf_k=None,
    )


@pytest.mark.asyncio
async def test_retrieve_method_returns_list(retriever, mock_hybrid_retriever, mock_reranker):
    """Verify retrieve() returns List[RerankedSearchResult]."""
    mock_hybrid_retriever.search.return_value = HybridSearchResponse(
        query="test query", total_results=0, results=[], latency_ms=1.0
    )

    results = await retriever.retrieve("test query")
    assert isinstance(results, list)
    assert len(results) == 0

