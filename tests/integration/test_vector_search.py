"""Integration tests for semantic vector retrieval with deterministic ranking datasets."""

import uuid
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document, DocumentStatus
from app.schemas.retrieval import VectorSearchResponse
from app.services.embeddings.factory import get_embedding_provider
from app.services.retrieval.vector import VectorRetriever


@pytest.mark.asyncio
async def test_deterministic_cosine_ranking_order(test_db: AsyncSession):
    """
    Verify deterministic semantic ranking where:
        Chunk A (highly relevant) > Chunk B (somewhat relevant) > Chunk C (unrelated)
    """
    provider = get_embedding_provider()

    # Seed Document
    doc = Document(
        id=uuid.uuid4(),
        filename="ai_systems.pdf",
        original_filename="ai_systems.pdf",
        file_type="pdf",
        file_size_bytes=10240,
        file_hash_sha256="hash_ai_systems_001",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    # Define 3 chunks with clear semantic differentiation
    text_a = (
        "Enterprise RAG knowledge assistants leverage dense vector retrieval and pgvector "
        "embeddings to retrieve authoritative context and ground language models."
    )
    text_b = (
        "Relational database administration includes tuning PostgreSQL write-ahead logs, "
        "B-tree index configuration, and managing connection pool limits."
    )
    text_c = (
        "Traditional Neapolitan pizza baking requires fermented sourdough crust, "
        "San Marzano plum tomatoes, fresh basil, and buffalo mozzarella."
    )

    # Compute dense embeddings using the active provider
    vectors = await provider.embed_texts([text_a, text_b, text_c])

    chunk_a = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content=text_a,
        page_number=1,
        token_count=25,
        embedding=vectors[0],
        chunk_metadata={"section": "RAG Overview"},
    )
    chunk_b = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=1,
        content=text_b,
        page_number=2,
        token_count=22,
        embedding=vectors[1],
        chunk_metadata={"section": "DB Administration"},
    )
    chunk_c = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=2,
        content=text_c,
        page_number=3,
        token_count=20,
        embedding=vectors[2],
        chunk_metadata={"section": "Culinary"},
    )
    test_db.add_all([chunk_a, chunk_b, chunk_c])
    await test_db.commit()

    retriever = VectorRetriever(db=test_db, embedding_provider=provider)
    query = "How do enterprise RAG systems use vector embeddings and pgvector?"

    response: VectorSearchResponse = await retriever.search(query=query, top_k=5)

    assert response.total_results == 3
    results = response.results

    # Verify ranking strictly preserves A > B > C
    assert results[0].content == text_a, "Chunk A should be ranked #1"
    assert results[1].content == text_b, "Chunk B should be ranked #2"
    assert results[2].content == text_c, "Chunk C should be ranked #3"

    # Verify score monotonicity: Score(A) > Score(B) > Score(C)
    assert results[0].score > results[1].score > results[2].score
    # Verify distance monotonicity: Dist(A) < Dist(B) < Dist(C)
    assert results[0].distance < results[1].distance < results[2].distance

    # Verify score = 1.0 - distance
    for res in results:
        assert pytest.approx(res.score, abs=1e-4) == 1.0 - res.distance
        assert res.document_filename == "ai_systems.pdf"


@pytest.mark.asyncio
async def test_vector_search_top_k_bounds(test_db: AsyncSession):
    """Verify top_k parameter restricts candidate count accurately."""
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="top_k_test.txt",
        original_filename="top_k_test.txt",
        file_type="txt",
        file_size_bytes=5000,
        file_hash_sha256="hash_top_k_002",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    texts = [f"This is test knowledge chunk number {i} discussing machine learning." for i in range(5)]
    vectors = await provider.embed_texts(texts)

    chunks = [
        DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            chunk_index=i,
            content=texts[i],
            page_number=1,
            token_count=10,
            embedding=vectors[i],
        )
        for i in range(5)
    ]
    test_db.add_all(chunks)
    await test_db.commit()

    retriever = VectorRetriever(db=test_db, embedding_provider=provider)

    # top_k = 1
    resp_1 = await retriever.search("machine learning", top_k=1)
    assert len(resp_1.results) == 1
    assert resp_1.total_results == 1

    # top_k = 3
    resp_3 = await retriever.search("machine learning", top_k=3)
    assert len(resp_3.results) == 3

    # top_k = 20 (larger than available 5 chunks) -> should return all 5 chunks without error
    resp_20 = await retriever.search("machine learning", top_k=20)
    assert len(resp_20.results) == 5


@pytest.mark.asyncio
async def test_vector_search_document_id_filtering(test_db: AsyncSession):
    """Verify search can be cleanly scoped to a single document ID."""
    provider = get_embedding_provider()

    doc1 = Document(
        id=uuid.uuid4(),
        filename="doc_one.txt",
        original_filename="doc_one.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_doc_1",
        status=DocumentStatus.COMPLETED,
    )
    doc2 = Document(
        id=uuid.uuid4(),
        filename="doc_two.txt",
        original_filename="doc_two.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_doc_2",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add_all([doc1, doc2])
    await test_db.flush()

    t1 = "Document 1 specialized section regarding security policies."
    t2 = "Document 2 specialized section regarding security policies."
    v1 = await provider.embed_query(t1)
    v2 = await provider.embed_query(t2)

    c1 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc1.id,
        chunk_index=0,
        content=t1,
        embedding=v1,
    )
    c2 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc2.id,
        chunk_index=0,
        content=t2,
        embedding=v2,
    )
    test_db.add_all([c1, c2])
    await test_db.commit()

    retriever = VectorRetriever(db=test_db, embedding_provider=provider)

    # Scoped to doc1
    res_doc1 = await retriever.search("security policies", document_id=doc1.id)
    assert len(res_doc1.results) == 1
    assert res_doc1.results[0].document_id == doc1.id
    assert res_doc1.results[0].document_filename == "doc_one.txt"

    # Scoped to doc2
    res_doc2 = await retriever.search("security policies", document_id=doc2.id)
    assert len(res_doc2.results) == 1
    assert res_doc2.results[0].document_id == doc2.id
    assert res_doc2.results[0].document_filename == "doc_two.txt"


@pytest.mark.asyncio
async def test_vector_search_min_similarity_threshold(test_db: AsyncSession):
    """Verify min_similarity threshold excludes low-relevance chunks."""
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="threshold_test.txt",
        original_filename="threshold_test.txt",
        file_type="txt",
        file_size_bytes=2000,
        file_hash_sha256="hash_threshold_003",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    relevant_text = "Detailed guidelines on software engineering and automated testing in Python."
    unrelated_text = "The planetary orbit of Saturn includes magnificent ice and dust ring structures."

    vecs = await provider.embed_texts([relevant_text, unrelated_text])

    c_rel = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content=relevant_text,
        embedding=vecs[0],
    )
    c_unrel = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=1,
        content=unrelated_text,
        embedding=vecs[1],
    )
    test_db.add_all([c_rel, c_unrel])
    await test_db.commit()

    retriever = VectorRetriever(db=test_db, embedding_provider=provider)
    query = "software testing in Python"

    # Search with no threshold: returns both
    resp_all = await retriever.search(query=query, min_similarity=None)
    assert len(resp_all.results) == 2

    # High threshold should exclude the Saturn text
    high_threshold = resp_all.results[0].score - 0.05
    resp_filtered = await retriever.search(query=query, min_similarity=high_threshold)
    assert len(resp_filtered.results) == 1
    assert resp_filtered.results[0].content == relevant_text


@pytest.mark.asyncio
async def test_chunks_with_null_embeddings_are_ignored(test_db: AsyncSession):
    """Verify chunks lacking vector embeddings are never returned."""
    provider = get_embedding_provider()

    doc = Document(
        id=uuid.uuid4(),
        filename="null_emb.txt",
        original_filename="null_emb.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_null_emb_004",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    c_null = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content="This chunk has no vector embedding.",
        embedding=None,
    )
    test_db.add(c_null)
    await test_db.commit()

    retriever = VectorRetriever(db=test_db, embedding_provider=provider)
    resp = await retriever.search("vector embedding", top_k=5)
    assert len(resp.results) == 0
    assert resp.total_results == 0
