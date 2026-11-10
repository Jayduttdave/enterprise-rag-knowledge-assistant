"""Pydantic schemas and domain models for the RAG Evaluation Framework."""

from enum import Enum
import time
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, Field


class CaseType(str, Enum):
    """Taxonomy of evaluation query categories."""

    FACTUAL = "factual"
    TECHNICAL = "technical"
    MULTI_HOP = "multi_hop"
    EXACT_MATCH = "exact_match"
    COMPARISON = "comparison"
    UNSUPPORTED = "unsupported"
    AMBIGUOUS = "ambiguous"
    CONTRADICTORY = "contradictory"
    SCOPED = "scoped"


class EvaluationMode(str, Enum):
    """Operating execution mode of an evaluation run."""

    FULL = "full"
    RETRIEVAL_ONLY = "retrieval_only"


class RetrievalStrategy(str, Enum):
    """Candidate retrieval engine strategy evaluated."""

    VECTOR = "vector"
    LEXICAL = "lexical"
    HYBRID = "hybrid"
    RERANKED = "reranked"


class EvaluationCase(BaseModel):
    """Individual benchmark test case definition."""

    case_id: str = Field(..., description="Unique case identifier (e.g. 'rag-001')")
    case_type: CaseType = Field(..., description="Query classification category")
    question: str = Field(..., description="Input query to be evaluated")
    expected_answer: Optional[str] = Field(None, description="Exact or core expected factual answer string")
    reference_answer: Optional[str] = Field(None, description="Gold reference prose answer for semantic comparison")
    relevant_document_ids: List[str] = Field(default_factory=list, description="Authoritative relevant document IDs")
    relevant_chunk_ids: List[str] = Field(default_factory=list, description="Authoritative relevant chunk IDs")
    relevant_keywords: List[str] = Field(default_factory=list, description="Key domain tokens expected in evidence")
    document_id_scope: Optional[uuid.UUID] = Field(None, description="Document UUID to restrict retrieval scope")
    is_refusal_expected: bool = Field(default=False, description="True if evidence is intentionally absent/refused")
    is_contradiction_expected: bool = Field(default=False, description="True if evidence contains conflicting facts")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Arbitrary case metadata")


class RetrievalMetrics(BaseModel):
    """Standard ranking and recall metrics across the evaluation dataset."""

    recall_at_1: float = Field(default=0.0, ge=0.0, le=1.0)
    recall_at_3: float = Field(default=0.0, ge=0.0, le=1.0)
    recall_at_5: float = Field(default=0.0, ge=0.0, le=1.0)
    recall_at_10: float = Field(default=0.0, ge=0.0, le=1.0)
    precision_at_1: float = Field(default=0.0, ge=0.0, le=1.0)
    precision_at_3: float = Field(default=0.0, ge=0.0, le=1.0)
    precision_at_5: float = Field(default=0.0, ge=0.0, le=1.0)
    hit_rate_at_1: float = Field(default=0.0, ge=0.0, le=1.0)
    hit_rate_at_3: float = Field(default=0.0, ge=0.0, le=1.0)
    hit_rate_at_5: float = Field(default=0.0, ge=0.0, le=1.0)
    mrr: float = Field(default=0.0, ge=0.0, le=1.0, description="Mean Reciprocal Rank")
    ndcg_at_5: float = Field(default=0.0, ge=0.0, le=1.0, description="Normalized Discounted Cumulative Gain @ 5")


class GroundingMetrics(BaseModel):
    """Empirical grounding metrics derived from Phase 9 claim-level evidence verification."""

    grounded_claim_ratio: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="supported_claims / total_claims across evaluable answers",
    )
    partial_claim_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    unsupported_claim_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    contradicted_claim_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    unverifiable_claim_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    refusal_accuracy: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Proportion of negative/unsupported cases correctly triggering refusal",
    )
    contradiction_detection_rate: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Proportion of contradictory cases correctly flagged as CONTRADICTED",
    )


class CitationMetrics(BaseModel):
    """Deterministic citation validity and coverage metrics."""

    citation_coverage: float = Field(default=0.0, ge=0.0, le=1.0, description="Valid evidence-supported claims ratio")
    citation_validity: float = Field(default=1.0, ge=0.0, le=1.0, description="Valid source references ratio")
    citation_support_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    invalid_citation_rate: float = Field(default=0.0, ge=0.0, le=1.0, description="Hallucinated source reference ratio")


class AnswerRelevanceMetrics(BaseModel):
    """Lexical, exact-match, and semantic answer similarity metrics."""

    exact_match: Optional[float] = Field(None, ge=0.0, le=1.0)
    lexical_similarity: Optional[float] = Field(None, ge=0.0, le=1.0, description="Token F1 overlap with reference")
    semantic_similarity: Optional[float] = Field(None, ge=0.0, le=1.0, description="Embedding cosine similarity")
    context_relevance_lexical: Optional[float] = Field(None, ge=0.0, le=1.0)
    scope_compliance_rate: Optional[float] = Field(None, ge=0.0, le=1.0)
    llm_judge_score: Optional[float] = Field(None, ge=0.0, le=1.0, description="Supplementary LLM-as-judge score")


class LatencyMetrics(BaseModel):
    """End-to-end and stage-level latency distribution metrics."""

    mean_ms: float = Field(default=0.0)
    median_ms: float = Field(default=0.0)
    p95_ms: float = Field(default=0.0)
    p99_ms: float = Field(default=0.0)
    retrieval_mean_ms: float = Field(default=0.0)
    generation_mean_ms: float = Field(default=0.0)
    verification_mean_ms: float = Field(default=0.0)


class AggregateMetrics(BaseModel):
    """Unified container for all aggregated evaluation metric categories."""

    retrieval: RetrievalMetrics = Field(default_factory=RetrievalMetrics)
    grounding: Optional[GroundingMetrics] = None
    citation: Optional[CitationMetrics] = None
    answer: Optional[AnswerRelevanceMetrics] = None
    latency: LatencyMetrics = Field(default_factory=LatencyMetrics)


class CaseResult(BaseModel):
    """Detailed record of an individual evaluation case execution."""

    case_id: str
    case_type: CaseType
    question: str
    status: str = "success"  # "success" | "failure" | "error"
    retrieved_chunk_ids: List[str] = Field(default_factory=list)
    retrieved_document_ids: List[str] = Field(default_factory=list)
    generated_answer: Optional[str] = None
    reference_answer: Optional[str] = None
    is_refusal: bool = False
    verification_summary: Optional[Dict[str, int]] = None
    individual_metrics: Dict[str, Optional[float]] = Field(default_factory=dict)
    latency_ms: float = 0.0
    retrieval_latency_ms: float = 0.0
    generation_latency_ms: float = 0.0
    verification_latency_ms: float = 0.0
    error_type: Optional[str] = None
    error_message: Optional[str] = None


class EvaluationConfig(BaseModel):
    """Execution parameters and hyperparameters for an evaluation run."""

    dataset_version: str = "v1"
    mode: EvaluationMode = EvaluationMode.FULL
    retrieval_strategy: RetrievalStrategy = RetrievalStrategy.RERANKED
    top_k: int = 5
    candidate_k: int = 20
    reranking_enabled: bool = True
    generation_enabled: bool = True
    verification_enabled: bool = True
    judge_enabled: bool = False
    embedding_model: str = "all-MiniLM-L6-v2"
    llm_provider: str = "ollama"
    llm_model: str = "llama3:8b"


class RegressionThresholds(BaseModel):
    """Configurable quality gates for automated CI/regression assertions."""

    min_recall_at_5: float = 0.70
    min_hit_rate_at_5: float = 0.80
    min_grounded_claim_ratio: float = 0.80
    max_unsupported_claim_ratio: float = 0.15
    max_invalid_citation_rate: float = 0.05
    max_p95_latency_ms: float = 5000.0
    tolerance: float = 0.05


class RegressionCheckResult(BaseModel):
    """Outcome of quality gate and regression assertions."""

    passed: bool
    violations: List[str] = Field(default_factory=list)
    thresholds: Dict[str, float]
    actual_values: Dict[str, float]


class EvaluationReport(BaseModel):
    """Complete machine-readable and archival report for an evaluation run."""

    run_id: str
    timestamp: str
    dataset_version: str
    configuration: EvaluationConfig
    total_cases: int
    successful_cases: int
    failed_cases: int
    errored_cases: int
    metrics: AggregateMetrics
    metrics_by_category: Dict[str, Dict[str, float]] = Field(default_factory=dict)
    case_results: List[CaseResult] = Field(default_factory=list)
    regression_check: Optional[RegressionCheckResult] = None

