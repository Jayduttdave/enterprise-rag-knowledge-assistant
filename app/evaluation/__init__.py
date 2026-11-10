"""Enterprise RAG Evaluation Framework package."""

from app.evaluation.dataset import EvaluationDataset
from app.evaluation.evaluators import (
    BaseLLMJudge,
    DeterministicEvaluator,
    JudgeEvaluationResult,
    LLMJudge,
    MockLLMJudge,
)
from app.evaluation.regression import ComparisonReport, MetricDelta, RegressionChecker
from app.evaluation.reporting import EvaluationReporter
# app.evaluation.runner is imported lazily via __getattr__ to avoid
# Python RuntimeWarning when executing `python -m app.evaluation.runner`
from app.evaluation.schemas import (
    AggregateMetrics,
    AnswerRelevanceMetrics,
    CaseResult,
    CaseType,
    CitationMetrics,
    EvaluationCase,
    EvaluationConfig,
    EvaluationMode,
    EvaluationReport,
    GroundingMetrics,
    LatencyMetrics,
    RegressionCheckResult,
    RegressionThresholds,
    RetrievalMetrics,
    RetrievalStrategy,
)

__all__ = [
    "EvaluationDataset",
    "EvaluationRunner",
    "DeterministicEvaluator",
    "BaseLLMJudge",
    "MockLLMJudge",
    "LLMJudge",
    "JudgeEvaluationResult",
    "RegressionChecker",
    "ComparisonReport",
    "MetricDelta",
    "EvaluationReporter",
    "EvaluationCase",
    "CaseType",
    "EvaluationMode",
    "RetrievalStrategy",
    "RetrievalMetrics",
    "GroundingMetrics",
    "CitationMetrics",
    "AnswerRelevanceMetrics",
    "LatencyMetrics",
    "AggregateMetrics",
    "CaseResult",
    "EvaluationConfig",
    "RegressionThresholds",
    "RegressionCheckResult",
    "EvaluationReport",
]


def __getattr__(name: str):
    if name == "EvaluationRunner":
        from app.evaluation.runner import EvaluationRunner
        return EvaluationRunner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


