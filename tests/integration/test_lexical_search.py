"""Integration tests for sparse lexical full-text retrieval with exact-match datasets."""

import uuid
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document, DocumentStatus
from app.schemas.retrieval import LexicalSearchResponse
from app.services.retrieval.lexical import LexicalRetriever


@pytest.mark.asyncio
async def test_exact_rare_token_retrieval(test_db: AsyncSession):
    """
    Verify that lexical retrieval precisely identifies exact rare tokens and identifiers
    (such as CVE codes and pipeline IDs) that dense vector search might under-rank.
    """
    doc = Document(
        id=uuid.uuid4(),
        filename="security_bulletin.txt",
        original_filename="security_bulletin.txt",
        file_type="txt",
        file_size_bytes=4000,
        file_hash_sha256="hash_sec_bulletin_01",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    text_a = (
        "Security bulletin: High-severity advisory CVE-2026-12345 resolves a remote "
        "deserialization vulnerability in the authentication service gateway."
    )
    text_b = (
        "Pipeline maintenance alert: Automated batch task RAG-PIPELINE-X9 failed during "
        "the scheduled embedding generation and indexing cycle."
    )
    text_c = (
        "General backend setup: Standard service configuration guidelines for FastAPI "
        "and relational database connection pool scaling."
    )

    c1 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content=text_a,
        page_number=1,
        token_count=20,
    )
    c2 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=1,
        content=text_b,
        page_number=2,
        token_count=18,
    )
    c3 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=2,
        content=text_c,
        page_number=3,
        token_count=16,
    )
    test_db.add_all([c1, c2, c3])
    await test_db.commit()

    retriever = LexicalRetriever(db=test_db)

    # 1. Search for specific CVE identifier
    resp_cve: LexicalSearchResponse = await retriever.search("CVE-2026-12345", top_k=5)
    assert resp_cve.total_results >= 1
    assert resp_cve.results[0].content == text_a
    assert resp_cve.results[0].score > 0.0

    # 2. Search for specific pipeline identifier
    resp_pipe: LexicalSearchResponse = await retriever.search("RAG-PIPELINE-X9", top_k=5)
    assert resp_pipe.total_results >= 1
    assert resp_pipe.results[0].content == text_b
    assert resp_pipe.results[0].score > 0.0


@pytest.mark.asyncio
async def test_deterministic_lexical_ranking_order(test_db: AsyncSession):
    """
    Verify deterministic lexical ranking where:
        Chunk A (exact phrase + term match) > Chunk B (partial term match) > Chunk C (no match)
    """
    doc = Document(
        id=uuid.uuid4(),
        filename="database_guide.txt",
        original_filename="database_guide.txt",
        file_type="txt",
        file_size_bytes=5000,
        file_hash_sha256="hash_db_guide_02",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    text_a = (
        "Production deployment notes for PostgreSQL 16: Enabling the pgvector extension "
        "and tuning the GIN index for full-text search."
    )
    text_b = (
        "PostgreSQL performance overview: Managing write-ahead logging and B-tree indexes."
    )
    text_c = (
        "Baking authentic sourdough pizza using Italian flour and fresh basil."
    )

    c1 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content=text_a,
        page_number=1,
        token_count=20,
    )
    c2 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=1,
        content=text_b,
        page_number=2,
        token_count=12,
    )
    c3 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=2,
        content=text_c,
        page_number=3,
        token_count=10,
    )
    test_db.add_all([c1, c2, c3])
    await test_db.commit()

    retriever = LexicalRetriever(db=test_db)
    query = 'PostgreSQL 16 "GIN index"'

    response = await retriever.search(query=query, top_k=5)

    # Chunk A contains PostgreSQL 16 AND exact phrase "GIN index"
    # Chunk B contains only PostgreSQL
    # Chunk C contains no matching terms
    assert response.total_results >= 2
    assert response.results[0].content == text_a
    assert response.results[1].content == text_b
    assert response.results[0].score > response.results[1].score

    # Chunk C should not appear in results
    assert not any(r.content == text_c for r in response.results)


@pytest.mark.asyncio
async def test_lexical_search_top_k_bounds(test_db: AsyncSession):
    """Verify top_k parameter restricts lexical candidate count."""
    doc = Document(
        id=uuid.uuid4(),
        filename="scale_test.txt",
        original_filename="scale_test.txt",
        file_type="txt",
        file_size_bytes=3000,
        file_hash_sha256="hash_scale_03",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    chunks = [
        DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            chunk_index=i,
            content=f"Engineering reference document {i} discussing software architecture.",
            token_count=10,
        )
        for i in range(6)
    ]
    test_db.add_all(chunks)
    await test_db.commit()

    retriever = LexicalRetriever(db=test_db)

    # top_k = 1
    resp_1 = await retriever.search("engineering architecture", top_k=1)
    assert len(resp_1.results) == 1

    # top_k = 3
    resp_3 = await retriever.search("engineering architecture", top_k=3)
    assert len(resp_3.results) == 3

    # top_k = 25 (exceeds available 6 chunks) -> returns all 6 without error
    resp_25 = await retriever.search("engineering architecture", top_k=25)
    assert len(resp_25.results) == 6


@pytest.mark.asyncio
async def test_lexical_search_document_id_filtering(test_db: AsyncSession):
    """Verify search is accurately scoped when document_id is provided."""
    doc1 = Document(
        id=uuid.uuid4(),
        filename="doc_alpha.txt",
        original_filename="doc_alpha.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_alpha",
        status=DocumentStatus.COMPLETED,
    )
    doc2 = Document(
        id=uuid.uuid4(),
        filename="doc_beta.txt",
        original_filename="doc_beta.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_beta",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add_all([doc1, doc2])
    await test_db.flush()

    c1 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc1.id,
        chunk_index=0,
        content="Alpha document section covering enterprise access tokens.",
    )
    c2 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc2.id,
        chunk_index=0,
        content="Beta document section covering enterprise access tokens.",
    )
    test_db.add_all([c1, c2])
    await test_db.commit()

    retriever = LexicalRetriever(db=test_db)

    # Scoped to doc1
    res_doc1 = await retriever.search("enterprise access tokens", document_id=doc1.id)
    assert len(res_doc1.results) == 1
    assert res_doc1.results[0].document_id == doc1.id
    assert res_doc1.results[0].document_filename == "doc_alpha.txt"

    # Scoped to doc2
    res_doc2 = await retriever.search("enterprise access tokens", document_id=doc2.id)
    assert len(res_doc2.results) == 1
    assert res_doc2.results[0].document_id == doc2.id
    assert res_doc2.results[0].document_filename == "doc_beta.txt"


@pytest.mark.asyncio
async def test_zero_matching_and_stop_word_queries(test_db: AsyncSession):
    """Verify non-matching or stop-word-only queries return 200 OK with empty results."""
    doc = Document(
        id=uuid.uuid4(),
        filename="sample_doc.txt",
        original_filename="sample_doc.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_sample_04",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    c = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content="Machine learning pipelines for intelligent document search.",
    )
    test_db.add(c)
    await test_db.commit()

    retriever = LexicalRetriever(db=test_db)

    # Stop words only
    resp_stop = await retriever.search("the and of in on at", top_k=5)
    assert resp_stop.total_results == 0
    assert resp_stop.results == []

    # Unmatched query
    resp_unmatched = await retriever.search("completely_unmatched_term_xyz", top_k=5)
    assert resp_unmatched.total_results == 0
    assert resp_unmatched.results == []
