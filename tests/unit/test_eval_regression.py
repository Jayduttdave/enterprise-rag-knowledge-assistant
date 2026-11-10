"""Unit tests for regression gate checks and baseline comparisons."""

import pytest
from app.evaluation.regression import RegressionChecker
from app.evaluation.schemas import (
    AggregateMetrics,
    EvaluationConfig,
    EvaluationReport,
    GroundingMetrics,
    LatencyMetrics,
    RegressionThresholds,
    RetrievalMetrics,
)


def _make_dummy_report(
    recall_at_5: float = 0.90,
    hit_rate_at_5: float = 0.95,
    grounded_claim_ratio: float = 0.90,
    unsupported_claim_ratio: float = 0.05,
    p95_latency_ms: float = 200.0,
    run_id: str = "run-1",
) -> EvaluationReport:
    metrics = AggregateMetrics(
        retrieval=RetrievalMetrics(
            recall_at_5=recall_at_5,
            hit_rate_at_5=hit_rate_at_5,
            mrr=0.85,
            ndcg_at_5=0.88,
        ),
        grounding=GroundingMetrics(
            grounded_claim_ratio=grounded_claim_ratio,
            unsupported_claim_ratio=unsupported_claim_ratio,
        ),
        latency=LatencyMetrics(
            mean_ms=100.0,
            p95_ms=p95_latency_ms,
        ),
    )
    return EvaluationReport(
        run_id=run_id,
        timestamp="2026-11-10T22:00:00Z",
        dataset_version="v1",
        configuration=EvaluationConfig(),
        total_cases=10,
        successful_cases=10,
        failed_cases=0,
        errored_cases=0,
        metrics=metrics,
    )


def test_regression_thresholds_pass():
    """Verify quality gate passes when all metrics exceed minimum thresholds."""
    report = _make_dummy_report(
        recall_at_5=0.85,
        hit_rate_at_5=0.90,
        grounded_claim_ratio=0.88,
        unsupported_claim_ratio=0.04,
        p95_latency_ms=300.0,
    )
    thresholds = RegressionThresholds(
        min_recall_at_5=0.70,
        min_hit_rate_at_5=0.80,
        min_grounded_claim_ratio=0.80,
        max_unsupported_claim_ratio=0.15,
        max_p95_latency_ms=5000.0,
    )

    result = RegressionChecker.check_thresholds(report, thresholds)
    assert result.passed is True
    assert len(result.violations) == 0


def test_regression_thresholds_fail_on_low_recall():
    """Verify quality gate fails when Recall@5 drops below threshold."""
    report = _make_dummy_report(recall_at_5=0.55)
    thresholds = RegressionThresholds(min_recall_at_5=0.70)

    result = RegressionChecker.check_thresholds(report, thresholds)
    assert result.passed is False
    assert any("Recall@5" in v for v in result.violations)


def test_regression_thresholds_fail_on_high_unsupported_claims():
    """Verify quality gate fails when unsupported claim ratio exceeds threshold."""
    report = _make_dummy_report(unsupported_claim_ratio=0.30)
    thresholds = RegressionThresholds(max_unsupported_claim_ratio=0.15)

    result = RegressionChecker.check_thresholds(report, thresholds)
    assert result.passed is False
    assert any("Unsupported Claim Ratio" in v for v in result.violations)


def test_compare_baselines_improvement_and_regression():
    """Verify comparative baseline delta analysis."""
    baseline = _make_dummy_report(recall_at_5=0.80, grounded_claim_ratio=0.80, run_id="baseline")
    # Current improved recall to 0.90, but regressed grounded_claim_ratio to 0.65
    current = _make_dummy_report(recall_at_5=0.90, grounded_claim_ratio=0.65, run_id="current")

    comp = RegressionChecker.compare_baselines(baseline, current, tolerance=0.05)

    assert comp.is_regression is True
    assert "grounding.grounded_claim_ratio" in comp.regressed_metrics
    assert "retrieval.recall@5" in comp.improved_metrics
    assert comp.deltas["retrieval.recall@5"].delta == 0.10
    assert comp.deltas["grounding.grounded_claim_ratio"].delta == -0.15


def test_compare_baselines_negligible_delta_within_tolerance():
    """Verify small floating point shifts within tolerance are not flagged as regressions."""
    baseline = _make_dummy_report(recall_at_5=0.85, run_id="base")
    current = _make_dummy_report(recall_at_5=0.83, run_id="curr")  # -0.02 delta, tolerance=0.05

    comp = RegressionChecker.compare_baselines(baseline, current, tolerance=0.05)
    assert comp.is_regression is False
    assert len(comp.regressed_metrics) == 0

