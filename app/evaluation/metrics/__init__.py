"""RAG evaluation metrics package."""

from app.evaluation.metrics.aggregate import aggregate_run_metrics, compute_metrics_by_category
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
from app.evaluation.metrics.retrieval import (
    hit_rate_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)

__all__ = [
    "recall_at_k",
    "precision_at_k",
    "hit_rate_at_k",
    "reciprocal_rank",
    "ndcg_at_k",
    "context_relevance_lexical",
    "calculate_grounding_metrics",
    "calculate_citation_metrics",
    "exact_match",
    "lexical_answer_similarity",
    "semantic_answer_similarity",
    "scope_compliance",
    "aggregate_latency_distribution",
    "aggregate_run_metrics",
    "compute_metrics_by_category",
]

