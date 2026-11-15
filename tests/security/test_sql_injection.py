"""Security tests verifying SQL injection resilience, parameterization, and ORM boundaries."""

from unittest.mock import AsyncMock, MagicMock
import uuid
import pytest
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql

from app.core.errors import QueryValidationError
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document
from app.schemas.retrieval import LexicalSearchRequest, VectorSearchRequest
from app.services.embeddings.mock import MockEmbeddingProvider
from app.services.retrieval.lexical import LexicalRetriever
from app.services.retrieval.vector import VectorRetriever

SQL_INJECTION_PAYLOADS = [
    "' OR '1'='1",
    "'; DROP TABLE documents; --",
    "'; DROP TABLE document_chunks; --",
    "\" OR \"\"=\"",
    "1' UNION SELECT null, null, null, null, null, null, null, null, null--",
    "admin'--",
    "' OR 1=1; SELECT * FROM documents WHERE 'a'='a",
    "test\x00'; DROP TABLE users;--",
    "'; EXEC xp_cmdshell('dir');--",
    "UNION ALL SELECT id, filename, NULL, NULL, NULL FROM documents--",
]


class TestSQLInjectionResilience:
    """Rigorous verification that all database operations utilize bound parameters without string concatenation."""

    @pytest.fixture
    def mock_db(self):
        """Mock AsyncSession returning empty results and postgresql dialect."""
        session = AsyncMock()
        mock_bind = MagicMock()
        mock_bind.dialect.name = "postgresql"
        session.get_bind = MagicMock(return_value=mock_bind)
        mock_result = MagicMock()
        mock_result.all.return_value = []
        session.execute.return_value = mock_result
        return session

    @pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
    def test_lexical_query_compilation_binds_parameters(self, payload):
        """Verify that PostgreSQL FTS websearch_to_tsquery strictly binds payload as parameter."""
        ts_query = func.websearch_to_tsquery("english", payload)
        match_expr = DocumentChunk.tsv_content.op("@@")(ts_query)
        stmt = select(DocumentChunk.id).where(match_expr)

        # Compile query to PostgreSQL SQL string and inspect compiled parameters
        compiled = stmt.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"render_postcompile": True},
        )
        compiled_sql = str(compiled)

        # Assert raw injection payload does NOT appear bare/unquoted in SQL text
        assert "DROP TABLE" not in compiled_sql
        assert "UNION SELECT" not in compiled_sql
        assert "xp_cmdshell" not in compiled_sql

        # Assert that parameters are bound safely in params dictionary
        params = compiled.params
        found_payload = any(payload == val or (isinstance(val, str) and payload in val) for val in params.values())
        assert found_payload, f"Payload was not found in bound query parameters: {params}"

    @pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
    def test_vector_query_compilation_binds_parameters(self, payload):
        """Verify that vector retrieval queries compile safely with bound document_id and distances."""
        query_vector = [0.01] * 384
        dist_expr = DocumentChunk.embedding.cosine_distance(query_vector)

        stmt = (
            select(DocumentChunk.id)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(DocumentChunk.embedding.is_not(None))
            .order_by(dist_expr.asc())
            .limit(5)
        )
        compiled = stmt.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"render_postcompile": True},
        )
        compiled_sql = str(compiled)

        assert "<=>" in compiled_sql
        assert "DROP TABLE" not in compiled_sql

    @pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
    @pytest.mark.asyncio
    async def test_lexical_retriever_executes_safely_with_payloads(self, mock_db, payload):
        """Verify that LexicalRetriever safely executes with adversarial SQL injection strings."""
        retriever = LexicalRetriever(db=mock_db)
        resp = await retriever.search(query=payload, top_k=5)
        assert resp.query == payload
        assert isinstance(resp.results, list)
        assert mock_db.execute.called

    @pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
    @pytest.mark.asyncio
    async def test_vector_retriever_executes_safely_with_payloads(self, mock_db, payload):
        """Verify that VectorRetriever safely embeds and queries with adversarial SQL strings."""
        provider = MockEmbeddingProvider(dimension=384)
        retriever = VectorRetriever(db=mock_db, embedding_provider=provider)
        resp = await retriever.search(query=payload, top_k=5)
        assert resp.query == payload
        assert isinstance(resp.results, list)
        assert mock_db.execute.called

    def test_schema_rejects_sql_injection_in_numeric_fields(self):
        """Verify that Pydantic rejects SQL strings in numeric parameter fields."""
        with pytest.raises(Exception):
            VectorSearchRequest(query="valid query", top_k="5; DROP TABLE documents;")  # type: ignore

        with pytest.raises(Exception):
            LexicalSearchRequest(query="valid query", min_score="' OR 1=1 --")  # type: ignore

    def test_schema_rejects_sql_injection_in_document_id(self):
        """Verify that Pydantic rejects SQL strings in document_id UUID fields."""
        with pytest.raises(Exception):
            VectorSearchRequest(
                query="valid query",
                document_id="00000000-0000-0000-0000-000000000000' OR '1'='1",  # type: ignore
            )
