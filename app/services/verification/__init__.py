"""Citation and evidence verification package for grounded RAG generation."""

from app.schemas.verification import (
    Claim,
    ClaimStatus,
    EvidenceReference,
    EvidenceType,
    OverallVerificationStatus,
    VerificationResult,
    VerificationSummary,
    VerifiedAskRequest,
    VerifiedAskResponse,
)
from app.services.verification.citation_parser import CitationParser
from app.services.verification.claim_extractor import (
    BaseClaimExtractor,
    ExtractedClaim,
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
    extract_best_matching_excerpt,
)
from app.services.verification.orchestrator import VerificationOrchestrator
from app.services.verification.source_validator import SourceValidator

__all__ = [
    "CitationParser",
    "SourceValidator",
    "BaseClaimExtractor",
    "ExtractedClaim",
    "MockClaimExtractor",
    "LLMClaimExtractor",
    "BaseEvidenceVerifier",
    "MockEvidenceVerifier",
    "LLMEvidenceVerifier",
    "extract_best_matching_excerpt",
    "BaseContradictionDetector",
    "MockContradictionDetector",
    "LLMContradictionDetector",
    "VerificationOrchestrator",
    "ClaimStatus",
    "EvidenceType",
    "OverallVerificationStatus",
    "EvidenceReference",
    "Claim",
    "VerificationSummary",
    "VerificationResult",
    "VerifiedAskRequest",
    "VerifiedAskResponse",
]

