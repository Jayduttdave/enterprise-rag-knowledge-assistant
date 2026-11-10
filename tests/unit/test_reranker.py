"""Unit tests for cross-encoder reranker abstraction, batching, lifecycle, and deterministic ranking."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import uuid
import numpy as np
import pytest
from app.core.errors import QueryValidationError, RerankingError
from app.schemas.retrieval import HybridSearchResult, RerankedSearchResult
from app.services.reranking.base import BaseReranker
from app.services.reranking.cross_encoder import CrossEncoderReranker
from app.services.reranking.factory import get_reranker, set_reranker
from app.services.reranking.mock import MockReranker


def make_hybrid_candidate(
    chunk_id: uuid.UUID,
    doc_id: uuid.UUID,
    content: str,
    rrf_score: float = 0.032,
    vector_rank: int = 1,
    lexical_rank: int = 2,
    idx: int = 0,
) -> HybridSearchResult:
    """Helper to construct a mock HybridSearchResult."""
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="test_doc.txt",
        content=content,
        page_number=1,
        chunk_index=idx,
        token_count=15,
        score=rrf_score,
        rrf_score=rrf_score,
        vector_rank=vector_rank,
        lexical_rank=lexical_rank,
        vector_score=0.91,
        lexical_score=0.45,
        sources=["vector", "lexical"],
        metadata={"section": "overview"},
    )


# ==============================================================================
# 1. Input Validation Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_empty_query_raises_validation_error():
    """Verify empty or whitespace-only search query raises QueryValidationError."""
    reranker = MockReranker()
    cand = make_hybrid_candidate(uuid.uuid4(), uuid.uuid4(), "Sample content")

    with pytest.raises(QueryValidationError) as exc_empty:
        await reranker.rerank("", [cand])
    assert "cannot be empty" in str(exc_empty.value)

    with pytest.raises(QueryValidationError) as exc_ws:
        await reranker.rerank("   \t\n  ", [cand])
    assert "cannot be empty" in str(exc_ws.value)


@pytest.mark.asyncio
async def test_non_string_query_raises_validation_error():
    """Verify non-string query inputs raise QueryValidationError in CrossEncoderReranker."""
    # Use mock model to avoid loading weights
    with patch("sentence_transformers.CrossEncoder"):
        reranker = CrossEncoderReranker()
        cand = make_hybrid_candidate(uuid.uuid4(), uuid.uuid4(), "Sample content")
        with pytest.raises(QueryValidationError) as exc:
            await reranker.rerank(12345, [cand])  # type: ignore
        assert "must be a string" in str(exc.value)


# ==============================================================================
# 2. Empty Candidate & Top-K Truncation Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_empty_candidates_returns_empty_list():
    """Verify empty candidate list cleanly returns empty list without invoking model."""
    reranker = MockReranker()
    result = await reranker.rerank("valid query", [])
    assert result == []


@pytest.mark.asyncio
async def test_top_k_truncation():
    """Verify top_k caps the number of reranked candidates returned."""
    reranker = MockReranker()
    doc_id = uuid.uuid4()
    candidates = [
        make_hybrid_candidate(uuid.uuid4(), doc_id, f"Candidate text {i}", idx=i)
        for i in range(10)
    ]

    results = await reranker.rerank("valid query", candidates, top_k=3)
    assert len(results) == 3


# ==============================================================================
# 3. Model Pair Construction, Batching & Score Attachment
# ==============================================================================


@pytest.mark.asyncio
async def test_pair_construction_and_batch_prediction():
    """
    Verify:
    1. (query, candidate.content) pairs are properly constructed.
    2. predict is called with correct batch_size and pairs.
    3. Scores are correctly attached to each candidate.
    """
    mock_model = MagicMock()
    # Mock predict returning 3 scores
    mock_model.predict.return_value = np.array([2.5, 8.1, -1.3], dtype=np.float32)

    with patch("sentence_transformers.CrossEncoder", return_value=mock_model):
        reranker = CrossEncoderReranker(batch_size=8)

        doc_id = uuid.uuid4()
        cands = [
            make_hybrid_candidate(uuid.uuid4(), doc_id, "Chunk one content", idx=0),
            make_hybrid_candidate(uuid.uuid4(), doc_id, "Chunk two content", idx=1),
            make_hybrid_candidate(uuid.uuid4(), doc_id, "Chunk three content", idx=2),
        ]

        query = "test search query"
        results = await reranker.rerank(query, cands, top_k=3)

        # Verify predict called with exact pairs and batch size
        expected_pairs = [
            (query, "Chunk one content"),
            (query, "Chunk two content"),
            (query, "Chunk three content"),
        ]
        mock_model.predict.assert_called_once_with(
            expected_pairs,
            batch_size=8,
            show_progress_bar=False,
            convert_to_numpy=True,
        )

        assert len(results) == 3
        # Chunk two had score 8.1, should rank 1st
        assert results[0].content == "Chunk two content"
        assert results[0].rerank_score == 8.1
        assert results[0].score == 8.1

        # Chunk one had score 2.5, should rank 2nd
        assert results[1].content == "Chunk one content"
        assert results[1].rerank_score == 2.5

        # Chunk three had score -1.3, should rank 3rd
        assert results[2].content == "Chunk three content"
        assert results[2].rerank_score == -1.3


# ==============================================================================
# 4. Deterministic Tie-Breaking
# ==============================================================================


@pytest.mark.asyncio
async def test_deterministic_tie_breaking_hierarchy():
    """
    When candidates tie on rerank_score:
    1. Higher rrf_score wins.
    2. If rrf_score also ties, lower str(chunk_id) wins.
    """
    reranker = MockReranker()
    doc_id = uuid.uuid4()

    id_a = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
    id_b = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
    id_c = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")

    # Both chunk A and B have rerank_score = 5.0, but A has higher rrf_score (0.04 > 0.02)
    cand_a = make_hybrid_candidate(id_a, doc_id, "Content A", rrf_score=0.04)
    cand_b = make_hybrid_candidate(id_b, doc_id, "Content B", rrf_score=0.02)
    # Chunk C has same rerank_score and same rrf_score as B, but str(id_b) < str(id_c)
    cand_c = make_hybrid_candidate(id_c, doc_id, "Content C", rrf_score=0.02)

    reranker.set_score_map({id_a: 5.0, id_b: 5.0, id_c: 5.0})

    results = await reranker.rerank("test query", [cand_c, cand_b, cand_a])

    assert len(results) == 3
    # 1st: id_a (higher rrf_score 0.04 vs 0.02)
    assert results[0].chunk_id == id_a
    # 2nd: id_b (tied rrf_score 0.02, but 'bbbb...' < 'cccc...')
    assert results[1].chunk_id == id_b
    # 3rd: id_c
    assert results[2].chunk_id == id_c


# ==============================================================================
# 5. Provenance Preservation & Zero Embedding Leakage
# ==============================================================================


@pytest.mark.asyncio
async def test_provenance_preservation_and_no_embedding_leak():
    """Verify all historical metadata from Phase 4, 5, 6 is preserved and no embedding leaks."""
    reranker = MockReranker()
    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()

    cand = HybridSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="architecture_spec.pdf",
        content="PostgreSQL pgvector HNSW indexing",
        page_number=4,
        chunk_index=12,
        token_count=180,
        score=0.0325,
        rrf_score=0.0325,
        vector_rank=1,
        lexical_rank=2,
        vector_score=0.92,
        lexical_score=0.48,
        sources=["vector", "lexical"],
        metadata={"chapter": "Database"},
    )

    reranker.set_score_map({chunk_id: 6.75})
    results = await reranker.rerank("pgvector indexing", [cand])

    assert len(results) == 1
    r = results[0]
    assert r.chunk_id == chunk_id
    assert r.document_id == doc_id
    assert r.document_filename == "architecture_spec.pdf"
    assert r.content == "PostgreSQL pgvector HNSW indexing"
    assert r.text == "PostgreSQL pgvector HNSW indexing"
    assert r.page_number == 4
    assert r.chunk_index == 12
    assert r.token_count == 180
    assert r.score == 6.75
    assert r.rerank_score == 6.75
    assert r.rrf_score == 0.0325
    assert r.vector_rank == 1
    assert r.lexical_rank == 2
    assert r.vector_score == 0.92
    assert r.lexical_score == 0.48
    assert r.sources == ["vector", "lexical"]
    assert r.metadata == {"chapter": "Database"}

    # Verify no raw vector embedding in dump
    dump = r.model_dump()
    assert "embedding" not in dump


# ==============================================================================
# 6. Model Lifecycle & Error Handling
# ==============================================================================


def test_factory_singleton_lifecycle():
    """Verify get_reranker() returns the same singleton instance across calls."""
    set_reranker(None)  # Reset
    r1 = get_reranker()
    r2 = get_reranker()
    assert r1 is r2
    set_reranker(None)  # Clean up


@pytest.mark.asyncio
async def test_model_inference_failure_raises_reranking_error():
    """Verify model inference exception is caught and wrapped in RerankingError."""
    mock_model = MagicMock()
    mock_model.predict.side_effect = RuntimeError("CUDA Out of Memory")

    with patch("sentence_transformers.CrossEncoder", return_value=mock_model):
        reranker = CrossEncoderReranker()
        cand = make_hybrid_candidate(uuid.uuid4(), uuid.uuid4(), "Content")

        with pytest.raises(RerankingError) as exc:
            await reranker.rerank("query", [cand])
        assert "Cross-encoder inference failed" in str(exc.value)
        assert "CUDA Out of Memory" in str(exc.value)


@pytest.mark.asyncio
async def test_async_worker_thread_execution():
    """Verify inference runs via asyncio.to_thread without blocking event loop."""
    mock_model = MagicMock()
    mock_model.predict.return_value = np.array([1.0], dtype=np.float32)

    with patch("sentence_transformers.CrossEncoder", return_value=mock_model):
        reranker = CrossEncoderReranker()
        cand = make_hybrid_candidate(uuid.uuid4(), uuid.uuid4(), "Content")

        with patch("asyncio.to_thread", wraps=asyncio.to_thread) as spy_to_thread:
            await reranker.rerank("query", [cand])
            spy_to_thread.assert_called_once()

