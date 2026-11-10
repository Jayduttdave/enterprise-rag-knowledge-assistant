"""Unit tests for HybridRetriever input validation, RRF ranking calculation, and tie-breaking."""

from unittest.mock import AsyncMock, MagicMock
import uuid
import pytest
from app.core.errors import QueryValidationError
from app.schemas.retrieval import (
    HybridSearchResult,
    LexicalSearchResponse,
    LexicalSearchResult,
    VectorSearchResponse,
    VectorSearchResult,
)
from app.services.retrieval.hybrid import HybridRetriever


def make_vector_chunk(
    chunk_id: uuid.UUID,
    doc_id: uuid.UUID,
    content: str,
    similarity: float = 0.85,
    idx: int = 0,
) -> VectorSearchResult:
    """Helper to construct a mock VectorSearchResult."""
    return VectorSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="test_doc.txt",
        content=content,
        page_number=1,
        chunk_index=idx,
        token_count=10,
        similarity=similarity,
        score=similarity,
        distance=1.0 - similarity,
        metadata={"section": "intro"},
    )


def make_lexical_chunk(
    chunk_id: uuid.UUID,
    doc_id: uuid.UUID,
    content: str,
    score: float = 0.45,
    idx: int = 0,
) -> LexicalSearchResult:
    """Helper to construct a mock LexicalSearchResult."""
    return LexicalSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="test_doc.txt",
        content=content,
        page_number=1,
        chunk_index=idx,
        token_count=10,
        score=score,
        metadata={"section": "intro"},
    )


@pytest.fixture
def mock_db_session():
    """Mock database session."""
    session = AsyncMock()
    mock_bind = MagicMock()
    mock_bind.dialect.name = "sqlite"
    session.get_bind = MagicMock(return_value=mock_bind)
    return session


@pytest.fixture
def mock_vector_retriever():
    """Mock VectorRetriever."""
    return AsyncMock()


@pytest.fixture
def mock_lexical_retriever():
    """Mock LexicalRetriever."""
    return AsyncMock()


@pytest.fixture
def hybrid_retriever(mock_db_session, mock_vector_retriever, mock_lexical_retriever):
    """Instantiate HybridRetriever with mock vector and lexical retrievers."""
    return HybridRetriever(
        db=mock_db_session,
        vector_retriever=mock_vector_retriever,
        lexical_retriever=mock_lexical_retriever,
        default_top_k=5,
        default_candidate_k=20,
        default_rrf_k=60,
    )


# ==============================================================================
# 1. Input Validation Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_empty_or_whitespace_query_raises_validation_error(hybrid_retriever):
    """Verify empty or whitespace-only queries raise QueryValidationError."""
    with pytest.raises(QueryValidationError) as exc:
        await hybrid_retriever.search("")
    assert "cannot be empty" in str(exc.value)

    with pytest.raises(QueryValidationError) as exc_ws:
        await hybrid_retriever.search("   \t\n  ")
    assert "cannot be empty" in str(exc_ws.value)


@pytest.mark.asyncio
async def test_non_string_query_raises_validation_error(hybrid_retriever):
    """Verify non-string queries raise QueryValidationError."""
    with pytest.raises(QueryValidationError) as exc:
        await hybrid_retriever.search(12345)  # type: ignore
    assert "must be a string" in str(exc.value)


@pytest.mark.asyncio
async def test_excessive_length_query_raises_validation_error(hybrid_retriever):
    """Verify queries exceeding 2000 characters raise QueryValidationError."""
    long_query = "word " * 500  # 2500 chars
    with pytest.raises(QueryValidationError) as exc:
        await hybrid_retriever.search(long_query)
    assert "exceeds maximum length" in str(exc.value)


@pytest.mark.asyncio
async def test_invalid_top_k_raises_validation_error(hybrid_retriever):
    """Verify top_k bounds validation."""
    with pytest.raises(QueryValidationError) as exc_0:
        await hybrid_retriever.search("valid query", top_k=0)
    assert "top_k must be an integer >= 1" in str(exc_0.value)

    with pytest.raises(QueryValidationError) as exc_101:
        await hybrid_retriever.search("valid query", top_k=101)
    assert "top_k cannot exceed maximum limit of 100" in str(exc_101.value)


@pytest.mark.asyncio
async def test_invalid_candidate_k_raises_validation_error(hybrid_retriever):
    """Verify candidate_k bounds validation."""
    with pytest.raises(QueryValidationError) as exc_0:
        await hybrid_retriever.search("valid query", candidate_k=0)
    assert "candidate_k must be an integer >= 1" in str(exc_0.value)

    with pytest.raises(QueryValidationError) as exc_101:
        await hybrid_retriever.search("valid query", candidate_k=101)
    assert "candidate_k cannot exceed maximum limit of 100" in str(exc_101.value)


@pytest.mark.asyncio
async def test_invalid_rrf_k_raises_validation_error(hybrid_retriever):
    """Verify rrf_k bounds validation."""
    with pytest.raises(QueryValidationError) as exc_0:
        await hybrid_retriever.search("valid query", rrf_k=0)
    assert "rrf_k must be an integer >= 1" in str(exc_0.value)


# ==============================================================================
# 2. Reciprocal Rank Fusion (RRF) Calculation & Deduplication Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_rrf_mathematical_score_and_fusion(
    hybrid_retriever, mock_vector_retriever, mock_lexical_retriever
):
    """
    Verify exact 1-based RRF score calculation:
    Chunk A: Vector rank 1, Lexical rank 2 -> RRF = 1/(60+1) + 1/(60+2) = 1/61 + 1/62 = 0.016393 + 0.016129 = 0.032522
    Chunk B: Vector rank 2, not in lexical -> RRF = 1/(60+2) = 1/62 = 0.016129
    Chunk C: Not in vector, Lexical rank 1 -> RRF = 1/(60+1) = 1/61 = 0.016393
    Expected order: Chunk A (0.032522) > Chunk C (0.016393) > Chunk B (0.016129)
    """
    doc_id = uuid.uuid4()
    chunk_a = uuid.uuid4()
    chunk_b = uuid.uuid4()
    chunk_c = uuid.uuid4()

    mock_vector_retriever.search.return_value = VectorSearchResponse(
        query="test query",
        total_results=2,
        results=[
            make_vector_chunk(chunk_a, doc_id, "Chunk A content", similarity=0.92, idx=0),
            make_vector_chunk(chunk_b, doc_id, "Chunk B content", similarity=0.88, idx=1),
        ],
        latency_ms=5.0,
    )

    mock_lexical_retriever.search.return_value = LexicalSearchResponse(
        query="test query",
        total_results=2,
        results=[
            make_lexical_chunk(chunk_c, doc_id, "Chunk C content", score=0.60, idx=2),
            make_lexical_chunk(chunk_a, doc_id, "Chunk A content", score=0.40, idx=0),
        ],
        latency_ms=4.0,
    )

    response = await hybrid_retriever.search(query="test query", top_k=5, rrf_k=60)

    assert response.total_results == 3
    results = response.results

    # 1. Chunk A should be first (in both retrievers)
    assert results[0].chunk_id == chunk_a
    expected_score_a = round(1.0 / 61 + 1.0 / 62, 6)
    assert results[0].rrf_score == expected_score_a
    assert results[0].score == expected_score_a
    assert results[0].vector_rank == 1
    assert results[0].lexical_rank == 2
    assert results[0].vector_score == 0.92
    assert results[0].lexical_score == 0.40
    assert set(results[0].sources) == {"vector", "lexical"}

    # 2. Chunk C should be second (rank 1 in lexical only)
    assert results[1].chunk_id == chunk_c
    expected_score_c = round(1.0 / 61, 6)
    assert results[1].rrf_score == expected_score_c
    assert results[1].vector_rank is None
    assert results[1].lexical_rank == 1
    assert results[1].vector_score is None
    assert results[1].lexical_score == 0.60
    assert results[1].sources == ["lexical"]

    # 3. Chunk B should be third (rank 2 in vector only)
    assert results[2].chunk_id == chunk_b
    expected_score_b = round(1.0 / 62, 6)
    assert results[2].rrf_score == expected_score_b
    assert results[2].vector_rank == 2
    assert results[2].lexical_rank is None
    assert results[2].vector_score == 0.88
    assert results[2].lexical_score is None
    assert results[2].sources == ["vector"]


@pytest.mark.asyncio
async def test_custom_rrf_k_parameter(
    hybrid_retriever, mock_vector_retriever, mock_lexical_retriever
):
    """Verify that a custom rrf_k (e.g. 20) correctly scales RRF scores."""
    doc_id = uuid.uuid4()
    chunk_a = uuid.uuid4()

    mock_vector_retriever.search.return_value = VectorSearchResponse(
        query="test query",
        total_results=1,
        results=[make_vector_chunk(chunk_a, doc_id, "Chunk A content", idx=0)],
        latency_ms=2.0,
    )
    mock_lexical_retriever.search.return_value = LexicalSearchResponse(
        query="test query",
        total_results=0,
        results=[],
        latency_ms=2.0,
    )

    response = await hybrid_retriever.search(query="test query", rrf_k=20)
    assert response.total_results == 1
    # 1 / (20 + 1) = 1/21 ~ 0.047619
    expected_score = round(1.0 / 21, 6)
    assert response.results[0].rrf_score == expected_score


@pytest.mark.asyncio
async def test_candidate_k_auto_promotion_when_less_than_top_k(
    hybrid_retriever, mock_vector_retriever, mock_lexical_retriever
):
    """
    If top_k=25 and candidate_k=10, candidate_k should be promoted to 25 so
    the candidate pool is at least as large as top_k.
    """
    mock_vector_retriever.search.return_value = VectorSearchResponse(
        query="test query", total_results=0, results=[], latency_ms=1.0
    )
    mock_lexical_retriever.search.return_value = LexicalSearchResponse(
        query="test query", total_results=0, results=[], latency_ms=1.0
    )

    await hybrid_retriever.search(query="test query", top_k=25, candidate_k=10)

    # Check the top_k argument passed to the underlying retrievers
    mock_vector_retriever.search.assert_called_once_with(
        query="test query", top_k=25, document_id=None
    )
    mock_lexical_retriever.search.assert_called_once_with(
        query="test query", top_k=25, document_id=None
    )


@pytest.mark.asyncio
async def test_deterministic_tie_breaking(
    hybrid_retriever, mock_vector_retriever, mock_lexical_retriever
):
    """
    When two candidates have identical RRF scores, tie-breaking must be deterministic:
    1. Lower best_rank comes first.
    2. If best_rank is also equal, chunk_id (lexicographical string) determines order.
    """
    doc_id = uuid.uuid4()
    # Create two deterministic UUIDs to test tie breaking
    id_low = uuid.UUID("00000000-0000-0000-0000-000000000001")
    id_high = uuid.UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")

    # Both are rank 1 in their respective single engines:
    # id_high is rank 1 in vector (RRF score = 1/61, best_rank = 1)
    # id_low is rank 1 in lexical (RRF score = 1/61, best_rank = 1)
    mock_vector_retriever.search.return_value = VectorSearchResponse(
        query="test query",
        total_results=1,
        results=[make_vector_chunk(id_high, doc_id, "High UUID chunk", idx=0)],
        latency_ms=1.0,
    )
    mock_lexical_retriever.search.return_value = LexicalSearchResponse(
        query="test query",
        total_results=1,
        results=[make_lexical_chunk(id_low, doc_id, "Low UUID chunk", idx=0)],
        latency_ms=1.0,
    )

    response = await hybrid_retriever.search(query="test query")
    assert response.total_results == 2
    # Both have score = 1/61 and best_rank = 1.
    # Therefore, id_low must come first due to str(chunk_id) ascending order!
    assert response.results[0].chunk_id == id_low
    assert response.results[1].chunk_id == id_high


@pytest.mark.asyncio
async def test_empty_retrievers_handled_gracefully(
    hybrid_retriever, mock_vector_retriever, mock_lexical_retriever
):
    """Verify empty results from either or both retrievers return a valid empty response."""
    # Both empty
    mock_vector_retriever.search.return_value = VectorSearchResponse(
        query="query", total_results=0, results=[], latency_ms=1.0
    )
    mock_lexical_retriever.search.return_value = LexicalSearchResponse(
        query="query", total_results=0, results=[], latency_ms=1.0
    )

    resp = await hybrid_retriever.search("query")
    assert resp.total_results == 0
    assert resp.results == []
    assert resp.latency_ms >= 0.0


@pytest.mark.asyncio
async def test_document_id_scoping_passed_to_both_retrievers(
    hybrid_retriever, mock_vector_retriever, mock_lexical_retriever
):
    """Verify document_id parameter is passed identically to both vector and lexical retrievers."""
    doc_id = uuid.uuid4()
    mock_vector_retriever.search.return_value = VectorSearchResponse(
        query="query", total_results=0, results=[], latency_ms=1.0
    )
    mock_lexical_retriever.search.return_value = LexicalSearchResponse(
        query="query", total_results=0, results=[], latency_ms=1.0
    )

    await hybrid_retriever.search("query", document_id=doc_id)

    mock_vector_retriever.search.assert_called_once_with(
        query="query", top_k=20, document_id=doc_id
    )
    mock_lexical_retriever.search.assert_called_once_with(
        query="query", top_k=20, document_id=doc_id
    )


@pytest.mark.asyncio
async def test_retrieve_method_satisfies_base_retriever_interface(
    hybrid_retriever, mock_vector_retriever, mock_lexical_retriever
):
    """Verify retrieve() returns a List[HybridSearchResult] directly."""
    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()

    mock_vector_retriever.search.return_value = VectorSearchResponse(
        query="query",
        total_results=1,
        results=[make_vector_chunk(chunk_id, doc_id, "Test content")],
        latency_ms=1.0,
    )
    mock_lexical_retriever.search.return_value = LexicalSearchResponse(
        query="query", total_results=0, results=[], latency_ms=1.0
    )

    results = await hybrid_retriever.retrieve("query", top_k=1)
    assert isinstance(results, list)
    assert len(results) == 1
    assert isinstance(results[0], HybridSearchResult)
    assert results[0].text == "Test content"

