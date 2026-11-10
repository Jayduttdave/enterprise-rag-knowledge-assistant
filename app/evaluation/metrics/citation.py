"""Deterministic citation metrics: coverage, validity, support rate, and invalid citation rate."""

from typing import Dict, List, Optional
from app.schemas.verification import ClaimStatus, VerificationResult


def calculate_citation_metrics(
    verification: Optional[VerificationResult],
    all_cited_source_ids: Optional[List[str]] = None,
) -> Dict[str, float]:
    """
    Calculate deterministic citation metrics from Phase 9 verification outputs.
    """
    metrics = {
        "citation_coverage": 0.0,
        "citation_validity": 1.0,
        "citation_support_rate": 0.0,
        "invalid_citation_rate": 0.0,
    }

    if verification is None:
        return metrics

    metrics["citation_coverage"] = float(verification.citation_coverage)

    # Citation validity & invalid citation rate
    invalid_count = len(verification.invalid_citations)
    cited_ids = list(all_cited_source_ids or [])
    for c in verification.claims:
        cited_ids.extend(c.source_ids)
    cited_ids = list(set(cited_ids))

    total_citations = len(cited_ids) + invalid_count
    if total_citations > 0:
        metrics["citation_validity"] = round(len(cited_ids) / total_citations, 4)
        metrics["invalid_citation_rate"] = round(invalid_count / total_citations, 4)
    else:
        metrics["citation_validity"] = 1.0
        metrics["invalid_citation_rate"] = 0.0

    # Citation support rate: claims with citations that are supported
    claims_with_citations = [c for c in verification.claims if c.source_ids]
    if claims_with_citations:
        supported_with_citations = sum(
            1 for c in claims_with_citations if c.status == ClaimStatus.SUPPORTED
        )
        metrics["citation_support_rate"] = round(
            supported_with_citations / len(claims_with_citations), 4
        )
    elif verification.claims:
        metrics["citation_support_rate"] = 0.0

    return metrics

