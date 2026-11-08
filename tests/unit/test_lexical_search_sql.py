"""Unit tests verifying PostgreSQL full-text search SQL compilation and GIN index compatibility."""

import uuid
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document


def test_postgres_fts_query_compilation():
    """Verify that websearch_to_tsquery and @@ compile correctly in PostgreSQL dialect."""
    query_text = "PostgreSQL 16 'HNSW indexing'"
    ts_query = func.websearch_to_tsquery("english", query_text)
    match_expr = DocumentChunk.tsv_content.op("@@")(ts_query)
    rank_expr = func.ts_rank_cd(DocumentChunk.tsv_content, ts_query).label("score")

    stmt = select(DocumentChunk.id, rank_expr).where(match_expr).order_by(rank_expr.desc()).limit(5)
    compiled_sql = str(stmt.compile(dialect=postgresql.dialect()))

    # Assert tsvector @@ websearch_to_tsquery is generated
    assert "document_chunks.tsv_content @@ websearch_to_tsquery" in compiled_sql

    # Assert ts_rank_cd is generated for cover-density ranking
    assert "ts_rank_cd(document_chunks.tsv_content, websearch_to_tsquery" in compiled_sql

    # Assert ORDER BY score descending
    assert "ORDER BY score DESC" in compiled_sql
    assert "LIMIT" in compiled_sql


def test_postgres_lexical_search_query_structure_and_gin_compatibility():
    """Verify complete lexical search query compiles with JOIN, projections, and WHERE clauses."""
    query_text = "CVE-2026-12345"
    target_doc_id = uuid.uuid4()
    min_score = 0.25

    ts_query = func.websearch_to_tsquery("english", query_text)
    match_expr = DocumentChunk.tsv_content.op("@@")(ts_query)
    rank_expr = func.ts_rank_cd(DocumentChunk.tsv_content, ts_query).label("rank_score")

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
            rank_expr,
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(match_expr)
        .where(DocumentChunk.document_id == target_doc_id)
        .where(func.ts_rank_cd(DocumentChunk.tsv_content, ts_query) >= min_score)
        .order_by(rank_expr.desc())
        .limit(10)
    )

    compiled_sql = str(stmt.compile(dialect=postgresql.dialect()))

    # Assert JOIN with documents table
    assert "JOIN documents ON document_chunks.document_id = documents.id" in compiled_sql

    # Assert GIN match condition
    assert "document_chunks.tsv_content @@" in compiled_sql

    # Assert document scoping filter
    assert "document_chunks.document_id =" in compiled_sql

    # Assert minimum score threshold filter
    assert ">=" in compiled_sql

    # Assert descending cover density ordering
    assert "DESC" in compiled_sql

    # Assert raw vector embedding is NOT selected
    assert "document_chunks.embedding," not in compiled_sql
    assert "document_chunks.embedding " not in compiled_sql.split("FROM")[0]
