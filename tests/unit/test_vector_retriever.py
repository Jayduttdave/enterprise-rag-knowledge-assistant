"""Unit tests for VectorRetriever input validation, ranking, and error handling."""

from unittest.mock import AsyncMock, MagicMock
import uuid
import pytest
from app.core.errors import EmbeddingError, QueryValidationError
from app.schemas.retrieval import VectorSearchResult
from app.services.embeddings.mock import MockEmbeddingProvider
from app.services.retrieval.vector import VectorRetriever


@pytest.fixture
def mock_db_session():
    """Mock database session returning sqlite dialect."""
    session = AsyncMock()
    mock_bind = MagicMock()
    mock_bind.dialect.name = "sqlite"
    session.get_bind = MagicMock(return_value=mock_bind)
    return session


@pytest.fixture
def retriever(mock_db_session):
    """Instantiate VectorRetriever with MockEmbeddingProvider."""
    provider = MockEmbeddingProvider(dimension=384)
    return VectorRetriever(db=mock_db_session, embedding_provider=provider)


@pytest.mark.asyncio
async def test_empty_query_raises_validation_error(retriever):
    """Verify that empty string or whitespace queries raise QueryValidationError."""
    with pytest.raises(QueryValidationError) as exc_info:
        await retriever.search("")
    assert "cannot be empty" in str(exc_info.value)

    with pytest.raises(QueryValidationError) as exc_info2:
        await retriever.search("   \n\t  ")
    assert "cannot be empty" in str(exc_info2.value)


@pytest.mark.asyncio
async def test_non_string_query_raises_validation_error(retriever):
    """Verify that non-string queries raise QueryValidationError."""
    with pytest.raises(QueryValidationError) as exc_info:
        await retriever.search(12345)  # type: ignore
    assert "must be a string" in str(exc_info.value)


@pytest.mark.asyncio
async def test_excessive_length_query_raises_validation_error(retriever):
    """Verify queries exceeding 2000 characters are rejected."""
    long_query = "word " * 600  # > 2000 chars
    with pytest.raises(QueryValidationError) as exc_info:
        await retriever.search(long_query)
    assert "exceeds maximum length" in str(exc_info.value)


@pytest.mark.asyncio
async def test_invalid_top_k_raises_validation_error(retriever):
    """Verify top_k must be an integer between 1 and 100."""
    with pytest.raises(QueryValidationError) as exc_0:
        await retriever.search("valid query", top_k=0)
    assert "top_k must be an integer >= 1" in str(exc_0.value)

    with pytest.raises(QueryValidationError) as exc_neg:
        await retriever.search("valid query", top_k=-5)
    assert "top_k must be an integer >= 1" in str(exc_neg.value)

    with pytest.raises(QueryValidationError) as exc_large:
        await retriever.search("valid query", top_k=101)
    assert "cannot exceed maximum limit of 100" in str(exc_large.value)


@pytest.mark.asyncio
async def test_invalid_min_similarity_raises_validation_error(retriever):
    """Verify min_similarity must be between -1.0 and 1.0."""
    with pytest.raises(QueryValidationError) as exc_low:
        await retriever.search("valid query", min_similarity=-1.5)
    assert "between -1.0 and 1.0" in str(exc_low.value)

    with pytest.raises(QueryValidationError) as exc_high:
        await retriever.search("valid query", min_similarity=1.5)
    assert "between -1.0 and 1.0" in str(exc_high.value)


@pytest.mark.asyncio
async def test_provider_embedding_failure_propagates_cleanly(mock_db_session):
    """Verify embedding provider failures raise EmbeddingError and do not crash."""
    failing_provider = AsyncMock()
    failing_provider.dimension = 384
    failing_provider.embed_query.side_effect = EmbeddingError("Model inference failed")

    retriever = VectorRetriever(db=mock_db_session, embedding_provider=failing_provider)

    with pytest.raises(EmbeddingError) as exc_info:
        await retriever.search("valid query")
    assert "Model inference failed" in str(exc_info.value)


@pytest.mark.asyncio
async def test_dimension_mismatch_raises_embedding_error(mock_db_session):
    """Verify query vector dimension mismatch raises EmbeddingError."""
    mismatched_provider = AsyncMock()
    mismatched_provider.dimension = 384
    # Returns 128 dimensions instead of 384
    mismatched_provider.embed_query.return_value = [0.1] * 128

    retriever = VectorRetriever(db=mock_db_session, embedding_provider=mismatched_provider)

    with pytest.raises(EmbeddingError) as exc_info:
        await retriever.search("valid query")
    assert "dimension mismatch" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_empty_knowledge_base_returns_empty_results(mock_db_session):
    """Verify search on empty database cleanly returns 0 results without errors."""
    mock_result = MagicMock()
    mock_result.all.return_value = []
    mock_db_session.execute.return_value = mock_result

    provider = MockEmbeddingProvider(dimension=384)
    retriever = VectorRetriever(db=mock_db_session, embedding_provider=provider)

    response = await retriever.search("test query", top_k=5)
    assert response.query == "test query"
    assert response.total_results == 0
    assert response.results == []
    assert response.latency_ms >= 0.0
    assert response.query_embedding_latency_ms is not None
    assert response.database_latency_ms is not None


def test_vector_search_result_text_computed_field():
    """Verify VectorSearchResult exposes both content and text alias."""
    chunk_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    res = VectorSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="test.pdf",
        content="Enterprise knowledge assistant chunk content",
        page_number=1,
        chunk_index=0,
        token_count=10,
        score=0.92,
        distance=0.08,
        metadata={"header": "Section 1"},
    )

    assert res.content == "Enterprise knowledge assistant chunk content"
    assert res.text == "Enterprise knowledge assistant chunk content"
    assert res.score == 0.92
    assert res.distance == 0.08

    dump = res.model_dump()
    assert dump["content"] == "Enterprise knowledge assistant chunk content"
    assert dump["text"] == "Enterprise knowledge assistant chunk content"
