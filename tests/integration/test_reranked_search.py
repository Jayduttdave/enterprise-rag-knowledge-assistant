"""Integration tests for two-stage hybrid retrieval and cross-encoder reranking."""

import uuid
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document, DocumentStatus
from app.schemas.retrieval import RerankedSearchResponse
from app.services.embeddings.factory import get_embedding_provider
from app.services.reranking.cross_encoder import CrossEncoderReranker
from app.services.reranking.mock import MockReranker
from app.services.retrieval.hybrid import HybridRetriever
from app.services.retrieval.reranked import RerankedRetriever


@pytest.mark.asyncio
async def test_reranker_reorders_hybrid_candidates(test_db: AsyncSession):
    """
    Verify the Cross-Encoder reorders candidates rather than preserving initial RRF rank:
    Deterministic scenario (Section 27):
    - Initial hybrid retrieval produces candidates A, B, C, D with RRF scores:
      A > B > C > D
    - Cross-encoder assigns scores:
      B (4.8) > D (3.7) > C (2.1) > A (1.2)
    - Final ranking must be: B > D > C > A
    - Original rrf_score, vector_rank, lexical_rank must survive as historical provenance.
    """
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="distributed_systems.txt",
        original_filename="distributed_systems.txt",
        file_type="txt",
        file_size_bytes=4096,
        file_hash_sha256="hash_dist_sys_001",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    # Seed 4 chunks with differing semantic and lexical properties
    text_a = "Consensus protocols in distributed storage: Raft leader election and log replication."
    text_b = "Byzantine fault tolerance and state machine replication under high network latency."
    text_c = "Distributed transactions via two-phase commit and write-ahead log recovery."
    text_d = "Eventual consistency and vector clocks in peer-to-peer distributed key-value datastores."

    texts = [text_a, text_b, text_c, text_d]
    vectors = await provider.embed_texts(texts)

    chunks = []
    for idx, (t, v) in enumerate(zip(texts, vectors)):
        chunk = DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            chunk_index=idx,
            content=t,
            embedding=v,
            token_count=len(t.split()),
        )
        test_db.add(chunk)
        chunks.append(chunk)

    await test_db.commit()

    chunk_a, chunk_b, chunk_c, chunk_d = chunks

    # Mock reranker with explicit scores that invert/shuffle the initial ordering
    mock_reranker = MockReranker(
        score_map={
            chunk_a.id: 1.2,
            chunk_b.id: 4.8,
            chunk_c.id: 2.1,
            chunk_d.id: 3.7,
        }
    )

    retriever = RerankedRetriever(
        db=test_db,
        reranker=mock_reranker,
        default_top_k=4,
        default_candidate_k=10,
    )

    response = await retriever.search(query="distributed replication", top_k=4)

    assert isinstance(response, RerankedSearchResponse)
    assert response.total_results == 4

    results = response.results
    # Verify final ordering matches reranker scores: B (4.8) > D (3.7) > C (2.1) > A (1.2)
    assert results[0].chunk_id == chunk_b.id
    assert results[0].rerank_score == 4.8
    assert results[0].score == 4.8

    assert results[1].chunk_id == chunk_d.id
    assert results[1].rerank_score == 3.7

    assert results[2].chunk_id == chunk_c.id
    assert results[2].rerank_score == 2.1

    assert results[3].chunk_id == chunk_a.id
    assert results[3].rerank_score == 1.2

    # Verify RRF score survived as historical provenance
    for r in results:
        assert r.rrf_score is not None
        assert r.rrf_score > 0.0
        assert r.sources is not None


@pytest.mark.asyncio
async def test_real_cross_encoder_precision_reordering(test_db: AsyncSession):
    """
    Verify real CrossEncoder model (cross-encoder/ms-marco-MiniLM-L-6-v2)
    correctly prioritizes the most specifically relevant candidate.
    """
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="indexing_internals.txt",
        original_filename="indexing_internals.txt",
        file_type="txt",
        file_size_bytes=3000,
        file_hash_sha256="hash_indexing_001",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    text_relevant = (
        "Hierarchical Navigable Small World graphs optimize approximate nearest neighbor vector search "
        "by organizing multi-layer graph skip-lists to achieve logarithmic search time."
    )
    text_tangential = (
        "PostgreSQL maintenance tasks include running autovacuum and reindexing B-tree indexes "
        "to prevent relational table bloat."
    )
    text_unrelated = (
        "Traditional French baguette baking requires high-hydration wheat flour dough, "
        "yeast, salt, and steam injection during oven baking."
    )

    texts = [text_relevant, text_tangential, text_unrelated]
    vectors = await provider.embed_texts(texts)

    chunks = []
    for idx, (t, v) in enumerate(zip(texts, vectors)):
        chunk = DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            chunk_index=idx,
            content=t,
            embedding=v,
            token_count=len(t.split()),
        )
        test_db.add(chunk)
        chunks.append(chunk)

    await test_db.commit()

    # Instantiate pipeline with real CrossEncoder
    real_reranker = CrossEncoderReranker(
        model_name="cross-encoder/ms-marco-MiniLM-L-6-v2",
        batch_size=16,
    )

    retriever = RerankedRetriever(
        db=test_db,
        reranker=real_reranker,
        default_top_k=3,
        default_candidate_k=10,
    )

    query = "How does HNSW graph indexing work in vector search?"
    response = await retriever.search(query=query, top_k=2)

    assert response.total_results >= 1
    top_result = response.results[0]
    # The specifically relevant chunk must be ranked #1
    assert top_result.chunk_id == chunks[0].id
    if len(response.results) > 1:
        assert top_result.rerank_score > response.results[1].rerank_score


@pytest.mark.asyncio
async def test_reranked_document_scoping_filter(test_db: AsyncSession):
    """Verify document_id scoping restricts results strictly to the target document."""
    provider = get_embedding_provider()

    doc1 = Document(
        id=uuid.uuid4(),
        filename="doc1.txt",
        original_filename="doc1.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_scope_1",
        status=DocumentStatus.COMPLETED,
    )
    doc2 = Document(
        id=uuid.uuid4(),
        filename="doc2.txt",
        original_filename="doc2.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_scope_2",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add_all([doc1, doc2])
    await test_db.flush()

    t1 = "Kubernetes pod orchestration and cluster deployment specifications."
    t2 = "PostgreSQL relational database connection pool scaling and query execution."
    v1, v2 = await provider.embed_texts([t1, t2])

    c1 = DocumentChunk(id=uuid.uuid4(), document_id=doc1.id, chunk_index=0, content=t1, embedding=v1)
    c2 = DocumentChunk(id=uuid.uuid4(), document_id=doc2.id, chunk_index=0, content=t2, embedding=v2)
    test_db.add_all([c1, c2])
    await test_db.commit()

    mock_reranker = MockReranker()
    retriever = RerankedRetriever(db=test_db, reranker=mock_reranker)

    # Scoped to doc2
    resp = await retriever.search(query="database query", document_id=doc2.id)
    assert resp.total_results == 1
    assert resp.results[0].document_id == doc2.id
    assert resp.results[0].chunk_id == c2.id


@pytest.mark.asyncio
async def test_reranked_telemetry_and_no_embedding_leak(test_db: AsyncSession):
    """Verify response includes performance telemetry and does not leak embedding vectors."""
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="telemetry_test.txt",
        original_filename="telemetry_test.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_telemetry_rerank",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    text = "Telemetry validation for reranked search latency components."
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

    mock_reranker = MockReranker()
    retriever = RerankedRetriever(db=test_db, reranker=mock_reranker)
    resp = await retriever.search(query="telemetry validation", top_k=1)

    assert resp.latency_ms >= 0.0
    assert resp.hybrid_latency_ms is not None and resp.hybrid_latency_ms >= 0.0
    assert resp.reranker_latency_ms is not None and resp.reranker_latency_ms >= 0.0
    assert resp.candidate_count == 1

    dumped = resp.results[0].model_dump()
    assert "embedding" not in dumped
