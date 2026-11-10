"""Unit tests for VerificationOrchestrator: zero-evidence short-circuiting, status rules, coverage, and end-to-end flow."""

import uuid
import pytest
from app.schemas.rag import SourceMetadata
from app.schemas.verification import (
    Claim,
    ClaimStatus,
    EvidenceReference,
    EvidenceType,
    OverallVerificationStatus,
)
from app.services.verification.claim_extractor import ExtractedClaim, MockClaimExtractor
from app.services.verification.evidence_verifier import MockEvidenceVerifier
from app.services.verification.orchestrator import VerificationOrchestrator


def _make_source(source_id: str, content: str) -> SourceMetadata:
    return SourceMetadata(
        source_id=source_id,
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_filename="architecture.pdf",
        content=content,
        page_number=1,
        chunk_index=0,
        token_count=10,
        rerank_score=2.0,
        rrf_score=0.03,
    )


def _make_dummy_claim(status: ClaimStatus, source_id: str = "S1") -> Claim:
    return Claim(
        claim_id=f"C_{status.value}",
        text=f"Dummy claim with status {status.value}",
        source_ids=[source_id],
        status=status,
        confidence=0.9,
        rationale="Evaluated",
        evidence=[
            EvidenceReference(
                source_id=source_id,
                chunk_id=uuid.uuid4(),
                document_id=uuid.uuid4(),
                excerpt="Excerpt",
                evidence_type=(
                    EvidenceType.SUPPORTING
                    if status == ClaimStatus.SUPPORTED
                    else (
                        EvidenceType.CONTRADICTORY
                        if status == ClaimStatus.CONTRADICTED
                        else EvidenceType.PARTIAL
                    )
                ),
            )
        ] if status in (ClaimStatus.SUPPORTED, ClaimStatus.PARTIALLY_SUPPORTED, ClaimStatus.CONTRADICTED) else [],
    )


def test_calculate_overall_status_rules():
    """Verify deterministic overall status logic according to Section 19."""
    orchestrator = VerificationOrchestrator()

    # Rule 1: Contradicted trumps everything
    claims_contra = [
        _make_dummy_claim(ClaimStatus.SUPPORTED),
        _make_dummy_claim(ClaimStatus.CONTRADICTED),
        _make_dummy_claim(ClaimStatus.UNSUPPORTED),
    ]
    assert orchestrator.calculate_overall_status(claims_contra) == OverallVerificationStatus.CONTRADICTED

    # Rule 2: Unsupported or unverifiable present without contradiction -> UNVERIFIED
    claims_unverified = [
        _make_dummy_claim(ClaimStatus.SUPPORTED),
        _make_dummy_claim(ClaimStatus.UNSUPPORTED),
    ]
    assert orchestrator.calculate_overall_status(claims_unverified) == OverallVerificationStatus.UNVERIFIED

    claims_unverifiable = [
        _make_dummy_claim(ClaimStatus.SUPPORTED),
        _make_dummy_claim(ClaimStatus.UNVERIFIABLE),
    ]
    assert orchestrator.calculate_overall_status(claims_unverifiable) == OverallVerificationStatus.UNVERIFIED

    # Rule 3: Partially supported present, all others supported -> PARTIALLY_VERIFIED
    claims_partial = [
        _make_dummy_claim(ClaimStatus.SUPPORTED),
        _make_dummy_claim(ClaimStatus.PARTIALLY_SUPPORTED),
    ]
    assert orchestrator.calculate_overall_status(claims_partial) == OverallVerificationStatus.PARTIALLY_VERIFIED

    # Rule 4: All supported -> VERIFIED
    claims_all_supported = [
        _make_dummy_claim(ClaimStatus.SUPPORTED),
        _make_dummy_claim(ClaimStatus.SUPPORTED),
    ]
    assert orchestrator.calculate_overall_status(claims_all_supported) == OverallVerificationStatus.VERIFIED

    # Rule 5: Empty claims -> UNVERIFIED
    assert orchestrator.calculate_overall_status([]) == OverallVerificationStatus.UNVERIFIED


def test_calculate_citation_coverage():
    """Verify citation coverage ratio according to Section 20."""
    orchestrator = VerificationOrchestrator()
    source_map = {"S1": _make_source("S1", "Content")}

    # 2 out of 3 supported/partial with valid evidence
    c1 = _make_dummy_claim(ClaimStatus.SUPPORTED, "S1")
    c2 = _make_dummy_claim(ClaimStatus.PARTIALLY_SUPPORTED, "S1")
    c3 = _make_dummy_claim(ClaimStatus.UNSUPPORTED, "S1")

    cov = orchestrator.calculate_citation_coverage([c1, c2, c3], source_map)
    assert cov == round(2 / 3, 4)

    # Empty claims
    assert orchestrator.calculate_citation_coverage([], source_map) == 0.0


@pytest.mark.asyncio
async def test_zero_evidence_short_circuits_without_llm():
    """Verify zero retrieved sources immediately returns UNVERIFIABLE result."""
    orchestrator = VerificationOrchestrator()

    result = await orchestrator.verify(
        query="What is the encryption key?",
        answer="I don't have enough information in the provided documents to answer that reliably.",
        evidence_sufficient=False,
        sources=[],
    )

    assert result.status == OverallVerificationStatus.UNVERIFIABLE
    assert result.citation_coverage == 0.0
    assert result.claims == []
    assert result.summary.total_claims == 0
    assert result.invalid_citations == []
    assert result.metadata.get("reason") == "zero_evidence_or_refusal"


@pytest.mark.asyncio
async def test_orchestrator_detects_invalid_citation_in_answer():
    """Verify citations referencing nonexistent source IDs (e.g. S99) are flagged in invalid_citations."""
    s1 = _make_source("S1", "PostgreSQL supports HNSW vector indexing.")
    sources = [s1]

    # Predefine claim citing S99
    custom_claims = [
        ExtractedClaim(claim_id="C1", text="PostgreSQL uses HNSW indexing", cited_source_ids=["S1"]),
        ExtractedClaim(claim_id="C2", text="Redis handles session state", cited_source_ids=["S99"]),
    ]

    extractor = MockClaimExtractor(predefined_claims=custom_claims)
    verifier = MockEvidenceVerifier()
    verifier.set_override("C1", ClaimStatus.SUPPORTED)
    verifier.set_override("C2", ClaimStatus.UNSUPPORTED)

    orchestrator = VerificationOrchestrator(
        claim_extractor=extractor,
        evidence_verifier=verifier,
    )

    answer = "PostgreSQL uses HNSW indexing [S1]. Redis handles session state [S99]."
    result = await orchestrator.verify(
        query="Explain system architecture",
        answer=answer,
        evidence_sufficient=True,
        sources=sources,
    )

    assert "S99" in result.invalid_citations
    assert len(result.claims) == 2
    assert result.summary.total_claims == 2
    assert result.summary.supported == 1
    assert result.summary.unsupported == 1
    assert result.status == OverallVerificationStatus.UNVERIFIED


@pytest.mark.asyncio
async def test_orchestrator_end_to_end_verified_pipeline():
    """Verify complete end-to-end verification pipeline produces VERIFIED status with valid evidence excerpts."""
    content = "PostgreSQL 16 with pgvector supports HNSW indexing with logarithmic search complexity."
    s1 = _make_source("S1", content)
    sources = [s1]

    orchestrator = VerificationOrchestrator()
    answer = "PostgreSQL 16 with pgvector supports HNSW indexing with logarithmic search complexity [S1]."

    result = await orchestrator.verify(
        query="How does PostgreSQL handle vector indexing?",
        answer=answer,
        evidence_sufficient=True,
        sources=sources,
    )

    assert result.status == OverallVerificationStatus.VERIFIED
    assert result.citation_coverage == 1.0
    assert len(result.claims) == 1
    assert result.claims[0].status == ClaimStatus.SUPPORTED
    assert len(result.claims[0].evidence) == 1
    assert result.claims[0].evidence[0].source_id == "S1"
    assert result.summary.supported == 1
    assert result.latency_ms > 0.0

