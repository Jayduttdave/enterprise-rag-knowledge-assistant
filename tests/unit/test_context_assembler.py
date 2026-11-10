"""Unit tests for ContextAssembler ordering, source labelling, and token/chunk budgeting."""

import uuid
import pytest
from app.schemas.retrieval import RerankedSearchResult
from app.services.generation.context import ContextAssembler, estimate_tokens


def make_reranked_candidate(
    chunk_id: uuid.UUID,
    doc_id: uuid.UUID,
    content: str,
    rerank_score: float = 3.5,
    idx: int = 0,
    page: int = 1,
) -> RerankedSearchResult:
    """Helper to construct a mock RerankedSearchResult."""
    return RerankedSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="system_architecture.pdf",
        content=content,
        page_number=page,
        chunk_index=idx,
        token_count=len(content.split()),
        score=rerank_score,
        rerank_score=rerank_score,
        rrf_score=0.032,
        vector_rank=1,
        lexical_rank=2,
        sources=["vector", "lexical"],
        metadata={"chapter": "Architecture"},
    )


def test_empty_candidates_returns_empty_context():
    """Verify empty candidate list produces empty formatted text and zero sources."""
    assembler = ContextAssembler()
    assembled = assembler.assemble([])

    assert assembled.formatted_text == ""
    assert assembled.sources == []
    assert assembled.chunk_count == 0
    assert assembled.total_tokens == 0


def test_context_preserves_reranker_rank_ordering():
    """
    Verify candidate rank ordering is strictly preserved:
    Candidate 1 (highest rerank_score) -> [S1]
    Candidate 2 (second highest) -> [S2]
    Candidate 3 (third highest) -> [S3]
    """
    assembler = ContextAssembler()
    doc_id = uuid.uuid4()

    c1 = make_reranked_candidate(uuid.uuid4(), doc_id, "Highest relevance content on HNSW", rerank_score=8.5, idx=0)
    c2 = make_reranked_candidate(uuid.uuid4(), doc_id, "Secondary relevance on vector indexing", rerank_score=5.2, idx=1)
    c3 = make_reranked_candidate(uuid.uuid4(), doc_id, "Lower relevance on database setup", rerank_score=1.1, idx=2)

    assembled = assembler.assemble([c1, c2, c3])

    assert assembled.chunk_count == 3
    assert len(assembled.sources) == 3

    assert assembled.sources[0].source_id == "S1"
    assert assembled.sources[0].chunk_id == c1.chunk_id
    assert assembled.sources[0].rerank_score == 8.5

    assert assembled.sources[1].source_id == "S2"
    assert assembled.sources[1].chunk_id == c2.chunk_id
    assert assembled.sources[1].rerank_score == 5.2

    assert assembled.sources[2].source_id == "S3"
    assert assembled.sources[2].chunk_id == c3.chunk_id
    assert assembled.sources[2].rerank_score == 1.1

    # Verify visual text formatting
    assert "[S1]" in assembled.formatted_text
    assert "[S2]" in assembled.formatted_text
    assert "[S3]" in assembled.formatted_text
    # Check that S1 appears before S2
    pos_s1 = assembled.formatted_text.index("[S1]")
    pos_s2 = assembled.formatted_text.index("[S2]")
    pos_s3 = assembled.formatted_text.index("[S3]")
    assert pos_s1 < pos_s2 < pos_s3


def test_max_chunks_budget_enforcement():
    """Verify context stops adding candidates when max_chunks budget is reached."""
    assembler = ContextAssembler(max_chunks=2)
    doc_id = uuid.uuid4()

    candidates = [
        make_reranked_candidate(uuid.uuid4(), doc_id, f"Passage content {i}", idx=i)
        for i in range(5)
    ]

    assembled = assembler.assemble(candidates, max_chunks=2)

    assert assembled.chunk_count == 2
    assert len(assembled.sources) == 2
    assert assembled.sources[0].source_id == "S1"
    assert assembled.sources[1].source_id == "S2"
    assert "[S3]" not in assembled.formatted_text


def test_max_tokens_budget_enforcement():
    """
    Verify context assembly stops adding lower-ranked candidates when token budget is exceeded,
    preserving higher-ranked candidates completely.
    """
    assembler = ContextAssembler(max_tokens=60)
    doc_id = uuid.uuid4()

    # Create candidates with known text length
    c1 = make_reranked_candidate(uuid.uuid4(), doc_id, "Short first chunk text.", idx=0)
    c2 = make_reranked_candidate(uuid.uuid4(), doc_id, "A very long detailed second chunk text " * 15, idx=1)
    c3 = make_reranked_candidate(uuid.uuid4(), doc_id, "Third chunk text.", idx=2)

    assembled = assembler.assemble([c1, c2, c3], max_tokens=60)

    # Should only include c1 because adding c2 would exceed 60 tokens
    assert assembled.chunk_count == 1
    assert len(assembled.sources) == 1
    assert assembled.sources[0].chunk_id == c1.chunk_id


def test_token_estimation_utility():
    """Verify estimate_tokens returns reasonable non-zero counts."""
    count = estimate_tokens("PostgreSQL 16 with pgvector HNSW indexing provides high-performance vector search.")
    assert count > 5
    assert isinstance(count, int)

