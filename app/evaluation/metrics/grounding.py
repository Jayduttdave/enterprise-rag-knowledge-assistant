"""Empirical grounding metrics derived from Phase 9 claim-level evidence verification."""

from typing import Dict, Optional
from app.schemas.verification import ClaimStatus, VerificationResult


def calculate_grounding_metrics(
    verification: Optional[VerificationResult],
    is_refusal_expected: bool = False,
    is_contradiction_expected: bool = False,
    is_actual_refusal: bool = False,
) -> Dict[str, Optional[float]]:
    """
    Compute claim-level grounding ratios and behavioral metrics from verification report.
    
    Metrics:
    - grounded_claim_ratio: supported_claims / total_claims
    - partial_claim_ratio: partially_supported_claims / total_claims
    - unsupported_claim_ratio: unsupported_claims / total_claims
    - contradicted_claim_ratio: contradicted_claims / total_claims
    - unverifiable_claim_ratio: unverifiable_claims / total_claims
    - refusal_accuracy: 1.0 if refusal expected and actual refusal occurred, else 0.0 (None if not expected)
    - contradiction_detection_rate: 1.0 if contradiction expected and detected, else 0.0 (None if not expected)
    """
    metrics: Dict[str, Optional[float]] = {
        "grounded_claim_ratio": 0.0,
        "partial_claim_ratio": 0.0,
        "unsupported_claim_ratio": 0.0,
        "contradicted_claim_ratio": 0.0,
        "unverifiable_claim_ratio": 0.0,
        "refusal_accuracy": None,
        "contradiction_detection_rate": None,
    }

    # Refusal accuracy
    if is_refusal_expected:
        metrics["refusal_accuracy"] = 1.0 if is_actual_refusal else 0.0
    elif is_actual_refusal:
        # If refusal occurred when evidence was expected
        metrics["refusal_accuracy"] = 0.0

    if verification is None or not verification.claims:
        # If refusal occurred as expected, groundedness is 1.0 (no unsupported claims made)
        if is_refusal_expected and is_actual_refusal:
            metrics["grounded_claim_ratio"] = 1.0
        return metrics

    total_claims = len(verification.claims)
    if total_claims == 0:
        return metrics

    supported = sum(1 for c in verification.claims if c.status == ClaimStatus.SUPPORTED)
    partial = sum(1 for c in verification.claims if c.status == ClaimStatus.PARTIALLY_SUPPORTED)
    unsupported = sum(1 for c in verification.claims if c.status == ClaimStatus.UNSUPPORTED)
    contradicted = sum(1 for c in verification.claims if c.status == ClaimStatus.CONTRADICTED)
    unverifiable = sum(1 for c in verification.claims if c.status == ClaimStatus.UNVERIFIABLE)

    metrics["grounded_claim_ratio"] = round(supported / total_claims, 4)
    metrics["partial_claim_ratio"] = round(partial / total_claims, 4)
    metrics["unsupported_claim_ratio"] = round(unsupported / total_claims, 4)
    metrics["contradicted_claim_ratio"] = round(contradicted / total_claims, 4)
    metrics["unverifiable_claim_ratio"] = round(unverifiable / total_claims, 4)

    # Contradiction detection rate
    if is_contradiction_expected:
        detected = (contradicted > 0) or (verification.status.value == "contradicted")
        metrics["contradiction_detection_rate"] = 1.0 if detected else 0.0

    return metrics

