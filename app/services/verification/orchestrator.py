"""Verification orchestrator coordinating claim extraction, citation validation, and evidence checking."""

import time
from typing import Dict, List, Optional
from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.rag import SourceMetadata
from app.schemas.verification import (
    Claim,
    ClaimStatus,
    OverallVerificationStatus,
    VerificationResult,
    VerificationSummary,
)
from app.services.verification.citation_parser import CitationParser
from app.services.verification.claim_extractor import (
    BaseClaimExtractor,
    LLMClaimExtractor,
    MockClaimExtractor,
)
from app.services.verification.contradiction_detector import (
    BaseContradictionDetector,
    LLMContradictionDetector,
    MockContradictionDetector,
)
from app.services.verification.evidence_verifier import (
    BaseEvidenceVerifier,
    LLMEvidenceVerifier,
    MockEvidenceVerifier,
)
from app.services.verification.source_validator import SourceValidator

logger = get_logger(__name__)


class VerificationOrchestrator:
    """
    Coordinates independent citation, claim, and evidence verification.
    
    Architectural pipeline:
    Generated Answer + Retrieved Sources
            │
            ▼
    Zero-Evidence Short-Circuit Check
            │
            ▼
    Citation Parsing & Source ID Validation
            │
            ▼
    Claim Extraction (BaseClaimExtractor)
            │
            ▼
    Evidence Verification (BaseEvidenceVerifier)
            │
            ▼
    Contradiction Detection (BaseContradictionDetector)
            │
            ▼
    Deterministic Overall Status & Coverage Calculation
    """

    def __init__(
        self,
        claim_extractor: Optional[BaseClaimExtractor] = None,
        evidence_verifier: Optional[BaseEvidenceVerifier] = None,
        contradiction_detector: Optional[BaseContradictionDetector] = None,
    ):
        settings = get_settings()
        self._claim_extractor = claim_extractor or (
            MockClaimExtractor() if settings.is_testing else LLMClaimExtractor()
        )
        self._evidence_verifier = evidence_verifier or (
            MockEvidenceVerifier() if settings.is_testing else LLMEvidenceVerifier()
        )
        self._contradiction_detector = contradiction_detector or (
            MockContradictionDetector() if settings.is_testing else LLMContradictionDetector()
        )

    def calculate_overall_status(self, claims: List[Claim]) -> OverallVerificationStatus:
        """
        Compute deterministic overall status based on strict logical rules.
        
        Rules:
        - Any contradicted claim -> CONTRADICTED
        - Any unsupported or unverifiable claim -> UNVERIFIED
        - Any partially supported claim (and remaining supported) -> PARTIALLY_VERIFIED
        - All claims supported (len(claims) > 0) -> VERIFIED
        - Zero claims -> UNVERIFIED
        """
        if not claims:
            return OverallVerificationStatus.UNVERIFIED

        statuses = [c.status for c in claims]

        if ClaimStatus.CONTRADICTED in statuses:
            return OverallVerificationStatus.CONTRADICTED

        if ClaimStatus.UNSUPPORTED in statuses or ClaimStatus.UNVERIFIABLE in statuses:
            return OverallVerificationStatus.UNVERIFIED

        if ClaimStatus.PARTIALLY_SUPPORTED in statuses:
            return OverallVerificationStatus.PARTIALLY_VERIFIED

        if all(s == ClaimStatus.SUPPORTED for s in statuses):
            return OverallVerificationStatus.VERIFIED

        return OverallVerificationStatus.UNVERIFIED

    def calculate_citation_coverage(
        self,
        claims: List[Claim],
        valid_source_map: Dict[str, SourceMetadata],
    ) -> float:
        """
        Calculate citation coverage ratio (claims_with_valid_evidence / total_claims).
        
        A claim has valid evidence if:
        1. status is SUPPORTED or PARTIALLY_SUPPORTED
        2. len(claim.evidence) > 0
        3. All source_ids in claim.evidence exist in valid_source_map
        """
        if not claims:
            return 0.0

        valid_count = 0
        for c in claims:
            if c.status in (ClaimStatus.SUPPORTED, ClaimStatus.PARTIALLY_SUPPORTED) and c.evidence:
                if all(ev.source_id in valid_source_map for ev in c.evidence):
                    valid_count += 1

        return round(valid_count / len(claims), 4)

    async def verify(
        self,
        query: str,
        answer: str,
        evidence_sufficient: bool,
        sources: List[SourceMetadata],
    ) -> VerificationResult:
        """
        Execute full citation and evidence verification pipeline.
        """
        total_start = time.perf_counter()

        # Step 1: Zero-evidence short-circuit (Section 16)
        if not sources or not evidence_sufficient or not answer.strip():
            total_latency = round((time.perf_counter() - total_start) * 1000, 2)
            logger.info("Verification short-circuited: zero sources or insufficient evidence.")
            return VerificationResult(
                status=OverallVerificationStatus.UNVERIFIABLE,
                citation_coverage=0.0,
                claims=[],
                summary=VerificationSummary(),
                invalid_citations=[],
                latency_ms=total_latency,
                claim_extraction_latency_ms=0.0,
                citation_parsing_latency_ms=0.0,
                evidence_verification_latency_ms=0.0,
                contradiction_detection_latency_ms=0.0,
                metadata={"reason": "zero_evidence_or_refusal"},
            )

        # Step 2: Citation parsing and source validation (Section 6 & 7)
        cit_start = time.perf_counter()
        source_validator = SourceValidator(retrieved_sources=sources)
        valid_source_map = source_validator.get_valid_source_map()

        answer_cited_ids = CitationParser.parse_citations(answer)
        valid_cited_ids, invalid_cited_ids = source_validator.validate_citations(answer_cited_ids)
        citation_parsing_ms = round((time.perf_counter() - cit_start) * 1000, 2)

        # Step 3: Claim extraction (Section 3 & 4)
        extract_start = time.perf_counter()
        extracted_claims = await self._claim_extractor.extract(answer=answer, sources=sources)
        claim_extraction_ms = round((time.perf_counter() - extract_start) * 1000, 2)

        if not extracted_claims:
            total_latency = round((time.perf_counter() - total_start) * 1000, 2)
            return VerificationResult(
                status=OverallVerificationStatus.UNVERIFIABLE,
                citation_coverage=0.0,
                claims=[],
                summary=VerificationSummary(),
                invalid_citations=invalid_cited_ids,
                latency_ms=total_latency,
                claim_extraction_latency_ms=claim_extraction_ms,
                citation_parsing_latency_ms=citation_parsing_ms,
                evidence_verification_latency_ms=0.0,
                contradiction_detection_latency_ms=0.0,
                metadata={"reason": "no_claims_extracted"},
            )

        # Step 4: Evidence verification per claim (Section 8)
        ev_start = time.perf_counter()
        verified_claims: List[Claim] = []
        for raw_claim in extracted_claims:
            claim_result = await self._evidence_verifier.verify(
                claim=raw_claim,
                sources=sources,
                valid_source_map=valid_source_map,
            )
            # Recheck any cited IDs against validator to record invalid ones
            _, claim_invalid = source_validator.validate_citations(raw_claim.cited_source_ids)
            for inv in claim_invalid:
                if inv not in invalid_cited_ids:
                    invalid_cited_ids.append(inv)

            verified_claims.append(claim_result)
        evidence_verification_ms = round((time.perf_counter() - ev_start) * 1000, 2)

        # Step 5: Contradiction detection (Section 13)
        contra_start = time.perf_counter()
        final_claims = await self._contradiction_detector.detect_contradictions(
            claims=verified_claims,
            sources=sources,
            valid_source_map=valid_source_map,
        )
        contradiction_detection_ms = round((time.perf_counter() - contra_start) * 1000, 2)

        # Step 6: Summary and Overall Status
        summary = VerificationSummary(
            total_claims=len(final_claims),
            supported=sum(1 for c in final_claims if c.status == ClaimStatus.SUPPORTED),
            partially_supported=sum(1 for c in final_claims if c.status == ClaimStatus.PARTIALLY_SUPPORTED),
            unsupported=sum(1 for c in final_claims if c.status == ClaimStatus.UNSUPPORTED),
            unverifiable=sum(1 for c in final_claims if c.status == ClaimStatus.UNVERIFIABLE),
            contradicted=sum(1 for c in final_claims if c.status == ClaimStatus.CONTRADICTED),
        )

        overall_status = self.calculate_overall_status(final_claims)
        citation_coverage = self.calculate_citation_coverage(final_claims, valid_source_map)
        total_latency = round((time.perf_counter() - total_start) * 1000, 2)

        logger.info(
            f"Verification completed: claims={len(final_claims)} status={overall_status.value} "
            f"coverage={citation_coverage} invalid_citations={len(invalid_cited_ids)} "
            f"latency_ms={total_latency}",
            extra={
                "claims_count": len(final_claims),
                "overall_status": overall_status.value,
                "citation_coverage": citation_coverage,
                "supported_count": summary.supported,
                "contradicted_count": summary.contradicted,
                "total_latency_ms": total_latency,
            },
        )

        return VerificationResult(
            status=overall_status,
            citation_coverage=citation_coverage,
            claims=final_claims,
            summary=summary,
            invalid_citations=invalid_cited_ids,
            latency_ms=total_latency,
            claim_extraction_latency_ms=claim_extraction_ms,
            citation_parsing_latency_ms=citation_parsing_ms,
            evidence_verification_latency_ms=evidence_verification_ms,
            contradiction_detection_latency_ms=contradiction_detection_ms,
        )

