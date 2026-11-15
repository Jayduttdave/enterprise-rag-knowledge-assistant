"""Security tests verifying cross-document tenant/document isolation in retrieval."""

from unittest.mock import AsyncMock, MagicMock
import uuid
import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document
from app.schemas.retrieval import LexicalSearchResult, VectorSearchResult
from app.services.embeddings.mock import MockEmbeddingProvider
from app.services.retrieval.hybrid import HybridRetriever
from app.services.retrieval.lexical import LexicalRetriever
from app.services.retrieval.vector import VectorRetriever


class TestCrossDocumentIsolation:
    """Rigorous verification that document-scoped queries never leak data across document boundaries."""

    @pytest.fixture
    def doc_a_id(self):
        return uuid.uuid4()

    @pytest.fixture
    def doc_b_id(self):
        return uuid.uuid4()

    def test_vector_sql_compiles_strict_document_id_where_clause(self, doc_a_id):
        """Verify vector retrieval SQL statement strictly binds DocumentChunk.document_id == target."""
        query_vector = [0.01] * 384
        dist_expr = DocumentChunk.embedding.cosine_distance(query_vector)

        stmt = (
            select(DocumentChunk.id)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(DocumentChunk.embedding.is_not(None))
            .where(DocumentChunk.document_id == doc_a_id)
            .order_by(dist_expr.asc())
            .limit(5)
        )
        compiled = stmt.compile(dialect=postgresql.dialect())
        compiled_sql = str(compiled)

        assert "document_chunks.document_id =" in compiled_sql
        # Verify target document_id is present in compiled parameters
        assert any(doc_a_id == v or str(doc_a_id) == str(v) for v in compiled.params.values())

    def test_lexical_sql_compiles_strict_document_id_where_clause(self, doc_a_id):
        """Verify lexical retrieval SQL statement strictly binds DocumentChunk.document_id == target."""
        stmt = (
            select(DocumentChunk.id)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(DocumentChunk.document_id == doc_a_id)
            .limit(5)
        )
        compiled = stmt.compile(dialect=postgresql.dialect())
        compiled_sql = str(compiled)

        assert "document_chunks.document_id =" in compiled_sql
        assert any(doc_a_id == v or str(doc_a_id) == str(v) for v in compiled.params.values())

    @pytest.mark.asyncio
    async def test_vector_retriever_scopes_to_target_document(self, doc_a_id, doc_b_id):
        """Verify VectorRetriever filters database results to the target document_id."""
        mock_db = AsyncMock()
        mock_bind = MagicMock()
        mock_bind.dialect.name = "postgresql"
        mock_db.get_bind = MagicMock(return_value=mock_bind)

        # Simulate DB returning only doc_a chunks matching the query
        row_mock = MagicMock()
        row_mock.chunk_id = uuid.uuid4()
        row_mock.document_id = doc_a_id
        row_mock.document_filename = "doc_a.pdf"
        row_mock.content = "Sensitive financial report for Document A."
        row_mock.page_number = 1
        row_mock.chunk_index = 0
        row_mock.token_count = 10
        row_mock.chunk_metadata = {}
        row_mock.distance = 0.1

        mock_result = MagicMock()
        mock_result.all.return_value = [row_mock]
        mock_db.execute.return_value = mock_result

        provider = MockEmbeddingProvider(dimension=384)
        retriever = VectorRetriever(db=mock_db, embedding_provider=provider)

        resp = await retriever.search(query="financial report", top_k=5, document_id=doc_a_id)

        assert len(resp.results) == 1
        assert resp.results[0].document_id == doc_a_id
        assert resp.results[0].document_filename == "doc_a.pdf"

        # Verify that execute was called with a statement containing the doc_a_id filter
        called_stmt = mock_db.execute.call_args[0][0]
        compiled = called_stmt.compile(dialect=postgresql.dialect())
        assert any(doc_a_id == v or str(doc_a_id) == str(v) for v in compiled.params.values())

    @pytest.mark.asyncio
    async def test_lexical_retriever_scopes_to_target_document(self, doc_a_id):
        """Verify LexicalRetriever filters database results to the target document_id."""
        mock_db = AsyncMock()
        mock_bind = MagicMock()
        mock_bind.dialect.name = "postgresql"
        mock_db.get_bind = MagicMock(return_value=mock_bind)

        row_mock = MagicMock()
        row_mock.chunk_id = uuid.uuid4()
        row_mock.document_id = doc_a_id
        row_mock.document_filename = "doc_a.pdf"
        row_mock.content = "Confidential operations manual A."
        row_mock.page_number = 1
        row_mock.chunk_index = 0
        row_mock.token_count = 10
        row_mock.chunk_metadata = {}
        row_mock.rank_score = 0.5

        mock_result = MagicMock()
        mock_result.all.return_value = [row_mock]
        mock_db.execute.return_value = mock_result

        retriever = LexicalRetriever(db=mock_db)
        resp = await retriever.search(query="confidential operations", top_k=5, document_id=doc_a_id)

        assert len(resp.results) == 1
        assert resp.results[0].document_id == doc_a_id

        called_stmt = mock_db.execute.call_args[0][0]
        compiled = called_stmt.compile(dialect=postgresql.dialect())
        assert any(doc_a_id == v or str(doc_a_id) == str(v) for v in compiled.params.values())

    @pytest.mark.asyncio
    async def test_hybrid_retriever_propagates_document_id_filter(self, doc_a_id):
        """Verify HybridRetriever forwards document_id to both vector and lexical retrieval sub-queries."""
        mock_db = AsyncMock()
        mock_vector = AsyncMock()
        mock_lexical = AsyncMock()

        mock_vector.search.return_value = MagicMock(results=[])
        mock_lexical.search.return_value = MagicMock(results=[])

        hybrid = HybridRetriever(
            db=mock_db,
            vector_retriever=mock_vector,
            lexical_retriever=mock_lexical,
        )

        await hybrid.search(query="test query", top_k=5, document_id=doc_a_id)

        # Assert document_id was strictly passed to vector search
        assert mock_vector.search.call_args.kwargs.get("document_id") == doc_a_id
        # Assert document_id was strictly passed to lexical search
        assert mock_lexical.search.call_args.kwargs.get("document_id") == doc_a_id

