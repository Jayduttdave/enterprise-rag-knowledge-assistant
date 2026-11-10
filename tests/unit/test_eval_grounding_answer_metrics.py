"""Unit tests for grounding, citation, answer relevance, and latency metrics."""

import uuid
import pytest
from app.evaluation.metrics.answer import (
    exact_match,
    lexical_answer_similarity,
    scope_compliance,
    semantic_answer_similarity,
)
from app.evaluation.metrics.citation import calculate_citation_metrics
from app.evaluation.metrics.context import context_relevance_lexical
from app.evaluation.metrics.grounding import calculate_grounding_metrics
from app.evaluation.metrics.latency import aggregate_latency_distribution
from app.schemas.verification import (
    Claim,
    ClaimStatus,
    OverallVerificationStatus,
    VerificationResult,
    VerificationSummary,
)


def _make_dummy_claim(status: ClaimStatus) -> Claim:
    return Claim(
        claim_id="C1",
        text="Statement",
        source_ids=["S1"],
        status=status,
        confidence=0.9,
        rationale="Evaluated",
        evidence=[],
    )


def test_grounding_metrics_calculation():
    """Verify claim-level grounding ratios calculation."""
    claims = [
        _make_dummy_claim(ClaimStatus.SUPPORTED),
        _make_dummy_claim(ClaimStatus.SUPPORTED),
        _make_dummy_claim(ClaimStatus.PARTIALLY_SUPPORTED),
        _make_dummy_claim(ClaimStatus.UNSUPPORTED),
    ]
    v_res = VerificationResult(
        status=OverallVerificationStatus.UNVERIFIED,
        citation_coverage=0.75,
        claims=claims,
        summary=VerificationSummary(total_claims=4, supported=2, partially_supported=1, unsupported=1),
        invalid_citations=[],
    )

    metrics = calculate_grounding_metrics(v_res)
    assert metrics["grounded_claim_ratio"] == 0.50  # 2/4
    assert metrics["partial_claim_ratio"] == 0.25   # 1/4
    assert metrics["unsupported_claim_ratio"] == 0.25 # 1/4
    assert metrics["contradicted_claim_ratio"] == 0.0


def test_refusal_accuracy():
    """Verify refusal accuracy on expected negative cases."""
    # Case where refusal was expected and system refused
    m_refused = calculate_grounding_metrics(
        verification=None,
        is_refusal_expected=True,
        is_actual_refusal=True,
    )
    assert m_refused["refusal_accuracy"] == 1.0
    assert m_refused["grounded_claim_ratio"] == 1.0  # Perfect grounding because it did not hallucinate

    # Case where refusal was expected but system hallucinated an answer
    m_failed_refusal = calculate_grounding_metrics(
        verification=None,
        is_refusal_expected=True,
        is_actual_refusal=False,
    )
    assert m_failed_refusal["refusal_accuracy"] == 0.0


def test_contradiction_detection_rate():
    """Verify contradiction detection rate metric."""
    claims = [_make_dummy_claim(ClaimStatus.CONTRADICTED)]
    v_res = VerificationResult(
        status=OverallVerificationStatus.CONTRADICTED,
        citation_coverage=1.0,
        claims=claims,
        summary=VerificationSummary(total_claims=1, contradicted=1),
        invalid_citations=[],
    )

    m = calculate_grounding_metrics(v_res, is_contradiction_expected=True)
    assert m["contradiction_detection_rate"] == 1.0


def test_citation_metrics():
    """Verify citation validity and invalid citation rates."""
    v_res = VerificationResult(
        status=OverallVerificationStatus.VERIFIED,
        citation_coverage=0.9,
        claims=[_make_dummy_claim(ClaimStatus.SUPPORTED)],
        summary=VerificationSummary(total_claims=1, supported=1),
        invalid_citations=["S99"],
    )

    metrics = calculate_citation_metrics(v_res, all_cited_source_ids=["S1"])
    assert metrics["citation_coverage"] == 0.9
    # 1 valid (S1), 1 invalid (S99) -> total 2 citations
    assert metrics["citation_validity"] == 0.50
    assert metrics["invalid_citation_rate"] == 0.50


def test_exact_match_metric():
    """Verify exact match metric normalizes casing/punctuation while preserving numbers."""
    assert exact_match("HNSW.", "hnsw") == 1.0
    assert exact_match("Result is 60.", "60") == 1.0
    # Numerical differences must never match
    assert exact_match("Configured value is 20.", "5") == 0.0


def test_lexical_answer_similarity():
    """Verify token F1 lexical overlap."""
    pred = "PostgreSQL 16 uses pgvector for high dimensional embeddings."
    ref = "PostgreSQL 16 utilizes pgvector for high-dimensional vector search."
    f1 = lexical_answer_similarity(pred, ref)
    assert 0.5 < f1 <= 1.0


def test_semantic_answer_similarity():
    """Verify embedding cosine similarity."""
    # Identical vectors
    v1 = [1.0, 0.0, 0.0]
    v2 = [1.0, 0.0, 0.0]
    assert semantic_answer_similarity(v1, v2) == 1.0

    # Orthogonal vectors
    v3 = [0.0, 1.0, 0.0]
    assert semantic_answer_similarity(v1, v3) == 0.0


def test_scope_compliance():
    """Verify document scope compliance."""
    allowed_id = str(uuid.uuid4())
    other_id = str(uuid.uuid4())

    # Compliant
    assert scope_compliance([allowed_id, allowed_id], allowed_id) == 1.0
    # Leakage
    assert scope_compliance([allowed_id, other_id], allowed_id) == 0.0
    # No scope specified
    assert scope_compliance([allowed_id, other_id], None) is None


def test_context_relevance_lexical():
    """Verify lexical context relevance keyword overlap."""
    q = "What is the HNSW graph indexing?"
    chunks = [
        "PostgreSQL 16 supports HNSW graph indexing for vector similarity search.",
        "Other unrelated content.",
    ]
    score = context_relevance_lexical(q, chunks)
    assert score > 0.5


def test_aggregate_latency_distribution():
    """Verify percentile calculation for latency samples."""
    samples = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]
    lat = aggregate_latency_distribution(samples)

    assert lat.mean_ms == 55.0
    assert lat.median_ms == 55.0
    assert lat.p95_ms > 90.0

