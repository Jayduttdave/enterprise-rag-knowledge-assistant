"""Integration tests for hybrid retrieval combining dense vector and sparse lexical search."""

import uuid
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document, DocumentStatus
from app.schemas.retrieval import HybridSearchResponse
from app.services.embeddings.factory import get_embedding_provider
from app.services.retrieval.hybrid import HybridRetriever


@pytest.mark.asyncio
async def test_hybrid_retrieval_combines_vector_and_lexical(test_db: AsyncSession):
    """
    Verify hybrid retrieval correctly fuses dense vector search and sparse lexical search:
    - Chunk A: High semantic match + exact keyword match -> surfaces as #1 via RRF summation.
    - Chunk B: Semantic match (paraphrase without exact keywords).
    - Chunk C: Exact rare keyword match (identifier).
    - Chunk D: Completely unrelated.
    """
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="database_internals.pdf",
        original_filename="database_internals.pdf",
        file_type="pdf",
        file_size_bytes=16384,
        file_hash_sha256="hash_db_internals_001",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    text_a = (
        "PostgreSQL 16 pgvector HNSW indexing provides fast approximate nearest neighbor "
        "search for vector embeddings directly inside relational database tables."
    )
    text_b = (
        "High-dimensional vector embeddings are searched efficiently using hierarchical "
        "navigable small-world graphs to locate semantically similar document passages."
    )
    text_c = (
        "Database maintenance bulletin: Check index status for pgvector extension and "
        "rebuild corrupted indexes using REINDEX TABLE document_chunks."
    )
    text_d = (
        "Culinary pastry recipes require cold unsalted butter, all-purpose flour, "
        "ice water, and a pinch of salt to achieve delicate flaky layers."
    )

    texts = [text_a, text_b, text_c, text_d]
    vectors = await provider.embed_texts(texts)

    chunks = []
    for idx, (t, v) in enumerate(zip(texts, vectors)):
        chunk = DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            chunk_index=idx,
            content=t,
            page_number=idx + 1,
            token_count=len(t.split()),
            embedding=v,
            chunk_metadata={"section": f"Section {idx}"},
        )
        test_db.add(chunk)
        chunks.append(chunk)

    await test_db.commit()

    retriever = HybridRetriever(db=test_db)
    query = "PostgreSQL pgvector HNSW indexing"

    response = await retriever.search(query=query, top_k=3, candidate_k=10, rrf_k=60)

    assert isinstance(response, HybridSearchResponse)
    assert response.total_results > 0
    assert len(response.results) <= 3

    # Top candidate should be Chunk A because it matches strongly on both vector and lexical
    top_result = response.results[0]
    assert top_result.chunk_id == chunks[0].id
    assert "vector" in top_result.sources
    assert "lexical" in top_result.sources
    assert top_result.vector_rank is not None
    assert top_result.lexical_rank is not None
    assert top_result.rrf_score > 0.0

    # Verify Chunk D (pastry) is NOT in top 3
    result_ids = [r.chunk_id for r in response.results]
    assert chunks[3].id not in result_ids


@pytest.mark.asyncio
async def test_hybrid_rare_identifier_resilience(test_db: AsyncSession):
    """
    Verify hybrid retrieval surfaces exact technical identifiers (e.g. CVE codes)
    via the lexical retriever even if the semantic vector similarity alone would be moderate.
    """
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="security_advisories.txt",
        original_filename="security_advisories.txt",
        file_type="txt",
        file_size_bytes=8192,
        file_hash_sha256="hash_sec_advisories_002",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    text_target = (
        "Critical Security Advisory CVE-2026-9999: Remote code execution vulnerability "
        "in legacy authentication session handler requires immediate patching."
    )
    text_distractor = (
        "General IT policy: Password rotation is recommended every ninety days "
        "for administrative and operator user accounts across the enterprise."
    )

    vectors = await provider.embed_texts([text_target, text_distractor])

    c_target = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content=text_target,
        page_number=1,
        token_count=20,
        embedding=vectors[0],
    )
    c_distractor = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=1,
        content=text_distractor,
        page_number=2,
        token_count=18,
        embedding=vectors[1],
    )
    test_db.add_all([c_target, c_distractor])
    await test_db.commit()

    retriever = HybridRetriever(db=test_db)
    query = "CVE-2026-9999 security advisory"

    response = await retriever.search(query=query, top_k=2)

    assert response.total_results >= 1
    # Target chunk must be rank 1
    assert response.results[0].chunk_id == c_target.id
    assert "lexical" in response.results[0].sources
    assert response.results[0].lexical_rank == 1


@pytest.mark.asyncio
async def test_hybrid_document_scoping_filter(test_db: AsyncSession):
    """Verify document_id scoping restricts results strictly to the designated document."""
    provider = get_embedding_provider()

    doc1 = Document(
        id=uuid.uuid4(),
        filename="doc_one.txt",
        original_filename="doc_one.txt",
        file_type="txt",
        file_size_bytes=2048,
        file_hash_sha256="hash_doc_one_001",
        status=DocumentStatus.COMPLETED,
    )
    doc2 = Document(
        id=uuid.uuid4(),
        filename="doc_two.txt",
        original_filename="doc_two.txt",
        file_type="txt",
        file_size_bytes=2048,
        file_hash_sha256="hash_doc_two_002",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add_all([doc1, doc2])
    await test_db.flush()

    text1 = "PostgreSQL configuration tuning for enterprise knowledge retrieval systems."
    text2 = "PostgreSQL connection pooling guidelines for high-concurrency microservices."

    vectors = await provider.embed_texts([text1, text2])

    c1 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc1.id,
        chunk_index=0,
        content=text1,
        embedding=vectors[0],
    )
    c2 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc2.id,
        chunk_index=0,
        content=text2,
        embedding=vectors[1],
    )
    test_db.add_all([c1, c2])
    await test_db.commit()

    retriever = HybridRetriever(db=test_db)

    # Scoped to doc1 only
    resp1 = await retriever.search(query="PostgreSQL", document_id=doc1.id)
    assert resp1.total_results == 1
    assert resp1.results[0].document_id == doc1.id

    # Scoped to doc2 only
    resp2 = await retriever.search(query="PostgreSQL", document_id=doc2.id)
    assert resp2.total_results == 1
    assert resp2.results[0].document_id == doc2.id


@pytest.mark.asyncio
async def test_hybrid_top_k_truncation(test_db: AsyncSession):
    """Verify top_k parameter strictly caps the returned result count."""
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="scaling_guide.txt",
        original_filename="scaling_guide.txt",
        file_type="txt",
        file_size_bytes=5000,
        file_hash_sha256="hash_scaling_001",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    texts = [f"System architecture benchmark chapter {i} regarding latency and throughput." for i in range(10)]
    vectors = await provider.embed_texts(texts)

    for i, (t, v) in enumerate(zip(texts, vectors)):
        chunk = DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            chunk_index=i,
            content=t,
            embedding=v,
        )
        test_db.add(chunk)
    await test_db.commit()

    retriever = HybridRetriever(db=test_db)
    response = await retriever.search(query="architecture latency", top_k=3, candidate_k=10)

    assert len(response.results) == 3
    assert response.total_results == 3
    # Check that scores are monotonically non-increasing
    scores = [r.rrf_score for r in response.results]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.asyncio
async def test_hybrid_response_telemetry_and_no_embedding_leak(test_db: AsyncSession):
    """Verify response includes performance telemetry and does not leak embedding vectors."""
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="telemetry_test.txt",
        original_filename="telemetry_test.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_telemetry_001",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    text = "Telemetry validation for hybrid search latency components."
    vector = (await provider.embed_texts([text]))[0]

    chunk = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content=text,
        embedding=vector,
    )
    test_db.add(chunk)
    await test_db.commit()

    retriever = HybridRetriever(db=test_db)
    resp = await retriever.search(query="telemetry validation", top_k=1)

    assert resp.latency_ms >= 0.0
    assert resp.vector_latency_ms is not None and resp.vector_latency_ms >= 0.0
    assert resp.lexical_latency_ms is not None and resp.lexical_latency_ms >= 0.0
    assert resp.fusion_latency_ms is not None and resp.fusion_latency_ms >= 0.0

    # Ensure no embedding field in model dump
    dumped = resp.results[0].model_dump()
    assert "embedding" not in dumped

