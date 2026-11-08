"""Unit tests verifying PostgreSQL + pgvector SQL compilation and HNSW index compatibility."""

import uuid
from sqlalchemy import select
from sqlalchemy.dialects import postgresql
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document


def test_postgres_pgvector_cosine_distance_operator_compilation():
    """Verify that pgvector cosine_distance compiles to the <=> operator in PostgreSQL dialect."""
    query_vector = [0.05] * 384
    dist_expr = DocumentChunk.embedding.cosine_distance(query_vector)
    distance_col = dist_expr.label("distance")

    stmt = select(DocumentChunk.id, distance_col).order_by(dist_expr.asc()).limit(5)
    compiled_sql = str(stmt.compile(dialect=postgresql.dialect()))

    # Assert <=> cosine distance operator is generated
    assert "<=>" in compiled_sql
    # Assert ORDER BY clause orders by cosine distance ascending
    assert "ORDER BY (document_chunks.embedding <=> " in compiled_sql
    # Assert LIMIT clause is present
    assert "LIMIT" in compiled_sql


def test_postgres_vector_search_query_structure_and_hnsw_compatibility():
    """Verify complete search query compiles with correct JOIN, projections, and WHERE clauses."""
    query_vector = [0.05] * 384
    target_doc_id = uuid.uuid4()
    min_similarity = 0.75
    max_distance = 1.0 - min_similarity

    dist_expr = DocumentChunk.embedding.cosine_distance(query_vector)
    distance_col = dist_expr.label("distance")

    stmt = (
        select(
            DocumentChunk.id.label("chunk_id"),
            DocumentChunk.document_id.label("document_id"),
            Document.filename.label("document_filename"),
            DocumentChunk.content.label("content"),
            DocumentChunk.page_number.label("page_number"),
            DocumentChunk.chunk_index.label("chunk_index"),
            DocumentChunk.token_count.label("token_count"),
            DocumentChunk.chunk_metadata.label("chunk_metadata"),
            distance_col,
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(DocumentChunk.embedding.is_not(None))
        .where(DocumentChunk.document_id == target_doc_id)
        .where(dist_expr <= max_distance)
        .order_by(dist_expr.asc())
        .limit(10)
    )

    compiled_sql = str(stmt.compile(dialect=postgresql.dialect()))

    # Check table join
    assert "JOIN documents ON document_chunks.document_id = documents.id" in compiled_sql

    # Check non-null embedding filter
    assert "document_chunks.embedding IS NOT NULL" in compiled_sql

    # Check document_id filter
    assert "document_chunks.document_id =" in compiled_sql

    # Check distance threshold filter
    assert "<=" in compiled_sql

    # Check ordering for HNSW activation
    assert "ORDER BY (document_chunks.embedding <=> " in compiled_sql

    # Verify raw vector column is NOT in the SELECT projection
    # (only chunk_id, document_id, filename, content, page_number, chunk_index, token_count, chunk_metadata, distance)
    assert "document_chunks.embedding," not in compiled_sql
    assert "document_chunks.embedding " not in compiled_sql.split("FROM")[0].replace("document_chunks.embedding <=> ", "")
