"""Metric aggregation engine computing dataset-wide and category-level summary metrics."""

from typing import Dict, List, Optional
import numpy as np
from app.evaluation.metrics.latency import aggregate_latency_distribution
from app.evaluation.schemas import (
    AggregateMetrics,
    AnswerRelevanceMetrics,
    CaseResult,
    CitationMetrics,
    GroundingMetrics,
    RetrievalMetrics,
)


def aggregate_run_metrics(
    case_results: List[CaseResult],
) -> AggregateMetrics:
    """
    Compute dataset-level aggregate metrics across all executed cases.
    """
    if not case_results:
        return AggregateMetrics()

    def _mean_metric(name: str) -> float:
        values = [
            res.individual_metrics[name]
            for res in case_results
            if name in res.individual_metrics and res.individual_metrics[name] is not None
        ]
        return round(float(np.mean(values)), 4) if values else 0.0

    def _optional_mean_metric(name: str) -> Optional[float]:
        values = [
            res.individual_metrics[name]
            for res in case_results
            if name in res.individual_metrics and res.individual_metrics[name] is not None
        ]
        return round(float(np.mean(values)), 4) if values else None

    # 1. Retrieval Metrics
    retrieval_agg = RetrievalMetrics(
        recall_at_1=_mean_metric("recall@1"),
        recall_at_3=_mean_metric("recall@3"),
        recall_at_5=_mean_metric("recall@5"),
        recall_at_10=_mean_metric("recall@10"),
        precision_at_1=_mean_metric("precision@1"),
        precision_at_3=_mean_metric("precision@3"),
        precision_at_5=_mean_metric("precision@5"),
        hit_rate_at_1=_mean_metric("hit_rate@1"),
        hit_rate_at_3=_mean_metric("hit_rate@3"),
        hit_rate_at_5=_mean_metric("hit_rate@5"),
        mrr=_mean_metric("mrr"),
        ndcg_at_5=_mean_metric("ndcg@5"),
    )

    # 2. Grounding Metrics
    grounding_agg = GroundingMetrics(
        grounded_claim_ratio=_mean_metric("grounded_claim_ratio"),
        partial_claim_ratio=_mean_metric("partial_claim_ratio"),
        unsupported_claim_ratio=_mean_metric("unsupported_claim_ratio"),
        contradicted_claim_ratio=_mean_metric("contradicted_claim_ratio"),
        unverifiable_claim_ratio=_mean_metric("unverifiable_claim_ratio"),
        refusal_accuracy=_optional_mean_metric("refusal_accuracy"),
        contradiction_detection_rate=_optional_mean_metric("contradiction_detection_rate"),
    )

    # 3. Citation Metrics
    citation_agg = CitationMetrics(
        citation_coverage=_mean_metric("citation_coverage"),
        citation_validity=_mean_metric("citation_validity"),
        citation_support_rate=_mean_metric("citation_support_rate"),
        invalid_citation_rate=_mean_metric("invalid_citation_rate"),
    )

    # 4. Answer Relevance Metrics
    answer_agg = AnswerRelevanceMetrics(
        exact_match=_optional_mean_metric("exact_match"),
        lexical_similarity=_optional_mean_metric("lexical_similarity"),
        semantic_similarity=_optional_mean_metric("semantic_similarity"),
        context_relevance_lexical=_optional_mean_metric("context_relevance_lexical"),
        scope_compliance_rate=_optional_mean_metric("scope_compliance"),
        llm_judge_score=_optional_mean_metric("llm_judge_score"),
    )

    # 5. Latency Metrics
    total_lats = [r.latency_ms for r in case_results if r.latency_ms > 0]
    ret_lats = [r.retrieval_latency_ms for r in case_results if r.retrieval_latency_ms > 0]
    gen_lats = [r.generation_latency_ms for r in case_results if r.generation_latency_ms > 0]
    ver_lats = [r.verification_latency_ms for r in case_results if r.verification_latency_ms > 0]

    latency_agg = aggregate_latency_distribution(
        total_latencies=total_lats,
        retrieval_latencies=ret_lats,
        generation_latencies=gen_lats,
        verification_latencies=ver_lats,
    )

    return AggregateMetrics(
        retrieval=retrieval_agg,
        grounding=grounding_agg,
        citation=citation_agg,
        answer=answer_agg,
        latency=latency_agg,
    )


def compute_metrics_by_category(
    case_results: List[CaseResult],
) -> Dict[str, Dict[str, float]]:
    """
    Break down key performance metrics by query CaseType.
    """
    by_category: Dict[str, List[CaseResult]] = {}
    for res in case_results:
        cat_key = res.case_type.value
        by_category.setdefault(cat_key, []).append(res)

    breakdown: Dict[str, Dict[str, float]] = {}
    for cat, cases in by_category.items():
        cat_agg = aggregate_run_metrics(cases)
        breakdown[cat] = {
            "cases_count": float(len(cases)),
            "recall@5": cat_agg.retrieval.recall_at_5,
            "hit_rate@5": cat_agg.retrieval.hit_rate_at_5,
            "mrr": cat_agg.retrieval.mrr,
            "grounded_claim_ratio": (
                cat_agg.grounding.grounded_claim_ratio if cat_agg.grounding else 0.0
            ),
            "citation_coverage": (
                cat_agg.citation.citation_coverage if cat_agg.citation else 0.0
            ),
            "latency_mean_ms": cat_agg.latency.mean_ms,
        }

    return breakdown

