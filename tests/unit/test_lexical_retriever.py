"""Unit tests for LexicalRetriever input validation, query parsing, and error handling."""

from unittest.mock import AsyncMock, MagicMock
import uuid
import pytest
from app.core.errors import QueryValidationError
from app.schemas.retrieval import LexicalSearchResult
from app.services.retrieval.lexical import LexicalRetriever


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
    """Instantiate LexicalRetriever with mocked database session."""
    return LexicalRetriever(db=mock_db_session)


@pytest.mark.asyncio
async def test_empty_query_raises_validation_error(retriever):
    """Verify empty string or whitespace queries raise QueryValidationError."""
    with pytest.raises(QueryValidationError) as exc_empty:
        await retriever.search("")
    assert "cannot be empty" in str(exc_empty.value)

    with pytest.raises(QueryValidationError) as exc_ws:
        await retriever.search("   \n\t  ")
    assert "cannot be empty" in str(exc_ws.value)


@pytest.mark.asyncio
async def test_non_string_query_raises_validation_error(retriever):
    """Verify non-string query inputs raise QueryValidationError."""
    with pytest.raises(QueryValidationError) as exc:
        await retriever.search(12345)  # type: ignore
    assert "must be a string" in str(exc.value)


@pytest.mark.asyncio
async def test_excessive_length_query_raises_validation_error(retriever):
    """Verify queries exceeding 2000 characters are rejected."""
    long_query = "keyword " * 500  # > 2000 chars
    with pytest.raises(QueryValidationError) as exc:
        await retriever.search(long_query)
    assert "exceeds maximum length" in str(exc.value)


@pytest.mark.asyncio
async def test_invalid_top_k_raises_validation_error(retriever):
    """Verify top_k must be an integer between 1 and 100."""
    with pytest.raises(QueryValidationError) as exc_0:
        await retriever.search("valid query", top_k=0)
    assert "top_k must be an integer >= 1" in str(exc_0.value)

    with pytest.raises(QueryValidationError) as exc_neg:
        await retriever.search("valid query", top_k=-10)
    assert "top_k must be an integer >= 1" in str(exc_neg.value)

    with pytest.raises(QueryValidationError) as exc_large:
        await retriever.search("valid query", top_k=101)
    assert "cannot exceed maximum limit of 100" in str(exc_large.value)


@pytest.mark.asyncio
async def test_invalid_min_score_raises_validation_error(retriever):
    """Verify min_score must be a non-negative float >= 0.0."""
    with pytest.raises(QueryValidationError) as exc_neg:
        await retriever.search("valid query", min_score=-0.5)
    assert "non-negative float >= 0.0" in str(exc_neg.value)


@pytest.mark.asyncio
async def test_stop_words_only_query_returns_empty_results(mock_db_session):
    """Verify query containing only English stop words returns 0 results safely without error."""
    mock_result = MagicMock()
    mock_result.all.return_value = []
    mock_db_session.execute.return_value = mock_result

    retriever = LexicalRetriever(db=mock_db_session)
    response = await retriever.search("the and of in on at", top_k=5)

    assert response.query == "the and of in on at"
    assert response.total_results == 0
    assert response.results == []
    assert response.latency_ms >= 0.0


@pytest.mark.asyncio
async def test_malformed_syntax_characters_handled_safely(mock_db_session):
    """Verify special syntax characters (&, |, !, (), quotes) do not crash query processing."""
    mock_result = MagicMock()
    mock_result.all.return_value = []
    mock_db_session.execute.return_value = mock_result

    retriever = LexicalRetriever(db=mock_db_session)
    # Characters that would break naive to_tsquery string formatting
    query_with_symbols = "CVE-2026-12345 & (!PostgreSQL | 16) 'quoted' \"phrase match\" --test"
    response = await retriever.search(query_with_symbols, top_k=5)

    assert response.total_results == 0
    assert response.results == []


@pytest.mark.asyncio
async def test_empty_knowledge_base_returns_empty_results(mock_db_session):
    """Verify search on empty database returns empty results cleanly."""
    mock_result = MagicMock()
    mock_result.all.return_value = []
    mock_db_session.execute.return_value = mock_result

    retriever = LexicalRetriever(db=mock_db_session)
    response = await retriever.search("PostgreSQL", top_k=5)

    assert response.total_results == 0
    assert response.results == []
    assert response.database_latency_ms is not None


def test_lexical_search_result_text_computed_field():
    """Verify LexicalSearchResult exposes both content and computed text alias."""
    chunk_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    res = LexicalSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="manual.pdf",
        content="PostgreSQL 16 full-text search with GIN index.",
        page_number=3,
        chunk_index=5,
        token_count=12,
        score=0.8421,
        metadata={"section": "Search"},
    )

    assert res.content == "PostgreSQL 16 full-text search with GIN index."
    assert res.text == "PostgreSQL 16 full-text search with GIN index."
    assert res.score == 0.8421

    dump = res.model_dump()
    assert dump["content"] == "PostgreSQL 16 full-text search with GIN index."
    assert dump["text"] == "PostgreSQL 16 full-text search with GIN index."
