"""Unit tests for ContradictionDetector: cross-source conflict detection and evidence mapping."""

import uuid
import pytest
from app.schemas.rag import SourceMetadata
from app.schemas.verification import (
    Claim,
    ClaimStatus,
    EvidenceReference,
    EvidenceType,
)
from app.services.verification.contradiction_detector import MockContradictionDetector


def _make_source(source_id: str, content: str) -> SourceMetadata:
    return SourceMetadata(
        source_id=source_id,
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_filename="doc.pdf",
        content=content,
        page_number=1,
        chunk_index=0,
        token_count=10,
        rerank_score=1.8,
        rrf_score=0.03,
    )


def _make_claim(claim_id: str, text: str, source_id: str, content: str) -> Claim:
    src = _make_source(source_id, content)
    ev = EvidenceReference(
        source_id=source_id,
        chunk_id=src.chunk_id,
        document_id=src.document_id,
        excerpt=content[:100],
        evidence_type=EvidenceType.SUPPORTING,
        start_offset=0,
        end_offset=min(100, len(content)),
        relevance_score=1.8,
    )
    return Claim(
        claim_id=claim_id,
        text=text,
        source_ids=[source_id],
        status=ClaimStatus.SUPPORTED,
        confidence=0.95,
        rationale="Supported by source",
        evidence=[ev],
    )


@pytest.mark.asyncio
async def test_detects_version_conflict_between_sources():
    """Verify contradiction detection when one source states Python 3.11 and another requires Python 3.12."""
    s1_text = "The application supports Python 3.11 runtimes."
    s2_text = "The runtime requires Python 3.12 only; earlier versions are unsupported."

    s1 = _make_source("S1", s1_text)
    s2 = _make_source("S2", s2_text)
    sources = [s1, s2]
    source_map = {"S1": s1, "S2": s2}

    claim = _make_claim("C1", "The application supports Python 3.11.", "S1", s1_text)
    detector = MockContradictionDetector()

    updated_claims = await detector.detect_contradictions([claim], sources, source_map)
    assert len(updated_claims) == 1
    c = updated_claims[0]

    assert c.status == ClaimStatus.CONTRADICTED
    assert "Contradiction detected" in c.rationale
    # Should have both supporting (S1) and contradictory (S2) evidence
    assert any(ev.evidence_type == EvidenceType.CONTRADICTORY for ev in c.evidence)
    assert "S2" in c.source_ids


@pytest.mark.asyncio
async def test_detects_numerical_policy_limit_conflict():
    """Verify contradiction detection when sources specify differing dollar amounts for a policy limit."""
    s1_text = "The maximum expense reimbursement limit is $5,000 per fiscal quarter."
    s2_text = "The maximum expense reimbursement limit is $10,000 per fiscal quarter."

    s1 = _make_source("S1", s1_text)
    s2 = _make_source("S2", s2_text)
    sources = [s1, s2]
    source_map = {"S1": s1, "S2": s2}

    claim = _make_claim("C1", "The maximum expense reimbursement limit is $5,000 per quarter.", "S1", s1_text)
    detector = MockContradictionDetector()

    updated_claims = await detector.detect_contradictions([claim], sources, source_map)
    assert updated_claims[0].status == ClaimStatus.CONTRADICTED
    assert any(ev.evidence_type == EvidenceType.CONTRADICTORY for ev in updated_claims[0].evidence)


@pytest.mark.asyncio
async def test_no_contradiction_when_sources_agree():
    """Verify consistent sources do not trigger false contradiction flags."""
    s1_text = "PostgreSQL 16 supports HNSW vector indexing."
    s2_text = "HNSW graphs enable approximate nearest neighbor search in PostgreSQL 16."

    s1 = _make_source("S1", s1_text)
    s2 = _make_source("S2", s2_text)
    sources = [s1, s2]
    source_map = {"S1": s1, "S2": s2}

    claim = _make_claim("C1", "PostgreSQL 16 supports HNSW vector indexing.", "S1", s1_text)
    detector = MockContradictionDetector()

    updated_claims = await detector.detect_contradictions([claim], sources, source_map)
    assert updated_claims[0].status == ClaimStatus.SUPPORTED


@pytest.mark.asyncio
async def test_explicit_override_marks_contradicted():
    """Verify test override correctly marks specific claim_id as contradicted."""
    s1 = _make_source("S1", "Some content")
    claim = _make_claim("C1", "Any claim text", "S1", "Some content")

    detector = MockContradictionDetector()
    detector.add_contradiction("C1")

    updated = await detector.detect_contradictions([claim], [s1], {"S1": s1})
    assert updated[0].status == ClaimStatus.CONTRADICTED
    assert any(ev.evidence_type == EvidenceType.CONTRADICTORY for ev in updated[0].evidence)

