"""Regression testing and baseline run comparison engine."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from app.evaluation.schemas import EvaluationReport, RegressionCheckResult, RegressionThresholds


class MetricDelta(BaseModel):
    """Comparative delta for an individual metric."""

    baseline: float
    current: float
    delta: float
    regressed: bool


class ComparisonReport(BaseModel):
    """Comparative analysis between a baseline run and current evaluation run."""

    baseline_run_id: str
    current_run_id: str
    is_regression: bool
    regressed_metrics: List[str] = Field(default_factory=list)
    improved_metrics: List[str] = Field(default_factory=list)
    deltas: Dict[str, MetricDelta] = Field(default_factory=dict)


class RegressionChecker:
    """
    Evaluates quality gates and asserts regression boundaries against baselines.
    """

    @classmethod
    def check_thresholds(
        cls,
        report: EvaluationReport,
        thresholds: Optional[RegressionThresholds] = None,
    ) -> RegressionCheckResult:
        """
        Assert evaluation run against configured quality gates.
        """
        thresh = thresholds or RegressionThresholds()
        violations: List[str] = []

        ret = report.metrics.retrieval
        ground = report.metrics.grounding
        cit = report.metrics.citation
        lat = report.metrics.latency

        actuals: Dict[str, float] = {
            "recall@5": ret.recall_at_5,
            "hit_rate@5": ret.hit_rate_at_5,
            "grounded_claim_ratio": ground.grounded_claim_ratio if ground else 0.0,
            "unsupported_claim_ratio": ground.unsupported_claim_ratio if ground else 0.0,
            "invalid_citation_rate": cit.invalid_citation_rate if cit else 0.0,
            "p95_latency_ms": lat.p95_ms,
        }

        # Check Recall@5
        if ret.recall_at_5 < thresh.min_recall_at_5:
            violations.append(
                f"Recall@5 ({ret.recall_at_5:.4f}) fell below minimum threshold ({thresh.min_recall_at_5:.4f})."
            )

        # Check Hit Rate@5
        if ret.hit_rate_at_5 < thresh.min_hit_rate_at_5:
            violations.append(
                f"Hit Rate@5 ({ret.hit_rate_at_5:.4f}) fell below minimum threshold ({thresh.min_hit_rate_at_5:.4f})."
            )

        # Check Grounded Claim Ratio (if full generation evaluated)
        if ground is not None and report.configuration.generation_enabled:
            if ground.grounded_claim_ratio < thresh.min_grounded_claim_ratio:
                violations.append(
                    f"Grounded Claim Ratio ({ground.grounded_claim_ratio:.4f}) fell below minimum threshold "
                    f"({thresh.min_grounded_claim_ratio:.4f})."
                )
            if ground.unsupported_claim_ratio > thresh.max_unsupported_claim_ratio:
                violations.append(
                    f"Unsupported Claim Ratio ({ground.unsupported_claim_ratio:.4f}) exceeded maximum threshold "
                    f"({thresh.max_unsupported_claim_ratio:.4f})."
                )

        # Check Invalid Citation Rate
        if cit is not None and report.configuration.verification_enabled:
            if cit.invalid_citation_rate > thresh.max_invalid_citation_rate:
                violations.append(
                    f"Invalid Citation Rate ({cit.invalid_citation_rate:.4f}) exceeded maximum threshold "
                    f"({thresh.max_invalid_citation_rate:.4f})."
                )

        # Check Latency P95
        if lat.p95_ms > thresh.max_p95_latency_ms:
            violations.append(
                f"P95 Latency ({lat.p95_ms:.2f} ms) exceeded maximum threshold ({thresh.max_p95_latency_ms:.2f} ms)."
            )

        passed = len(violations) == 0

        thresholds_dict = {
            "min_recall_at_5": thresh.min_recall_at_5,
            "min_hit_rate_at_5": thresh.min_hit_rate_at_5,
            "min_grounded_claim_ratio": thresh.min_grounded_claim_ratio,
            "max_unsupported_claim_ratio": thresh.max_unsupported_claim_ratio,
            "max_invalid_citation_rate": thresh.max_invalid_citation_rate,
            "max_p95_latency_ms": thresh.max_p95_latency_ms,
        }

        return RegressionCheckResult(
            passed=passed,
            violations=violations,
            thresholds=thresholds_dict,
            actual_values=actuals,
        )

    @classmethod
    def compare_baselines(
        cls,
        baseline: EvaluationReport,
        current: EvaluationReport,
        tolerance: float = 0.05,
    ) -> ComparisonReport:
        """
        Compare current evaluation run against a historical baseline with configurable tolerance.
        """
        deltas: Dict[str, MetricDelta] = {}
        regressed: List[str] = []
        improved: List[str] = []

        # Key metrics where higher is better
        higher_better = [
            ("retrieval.recall@5", baseline.metrics.retrieval.recall_at_5, current.metrics.retrieval.recall_at_5),
            ("retrieval.hit_rate@5", baseline.metrics.retrieval.hit_rate_at_5, current.metrics.retrieval.hit_rate_at_5),
            ("retrieval.mrr", baseline.metrics.retrieval.mrr, current.metrics.retrieval.mrr),
            ("retrieval.ndcg@5", baseline.metrics.retrieval.ndcg_at_5, current.metrics.retrieval.ndcg_at_5),
        ]

        if baseline.metrics.grounding and current.metrics.grounding:
            higher_better.append((
                "grounding.grounded_claim_ratio",
                baseline.metrics.grounding.grounded_claim_ratio,
                current.metrics.grounding.grounded_claim_ratio,
            ))

        if baseline.metrics.citation and current.metrics.citation:
            higher_better.append((
                "citation.coverage",
                baseline.metrics.citation.citation_coverage,
                current.metrics.citation.citation_coverage,
            ))

        for name, b_val, c_val in higher_better:
            delta = round(c_val - b_val, 4)
            is_reg = delta < -tolerance
            deltas[name] = MetricDelta(
                baseline=round(b_val, 4),
                current=round(c_val, 4),
                delta=delta,
                regressed=is_reg,
            )
            if is_reg:
                regressed.append(name)
            elif delta > tolerance:
                improved.append(name)

        # Lower is better: unsupported_claim_ratio, latency mean
        if baseline.metrics.grounding and current.metrics.grounding:
            b_un = baseline.metrics.grounding.unsupported_claim_ratio
            c_un = current.metrics.grounding.unsupported_claim_ratio
            d_un = round(c_un - b_un, 4)
            is_reg = d_un > tolerance
            deltas["grounding.unsupported_claim_ratio"] = MetricDelta(
                baseline=round(b_un, 4),
                current=round(c_un, 4),
                delta=d_un,
                regressed=is_reg,
            )
            if is_reg:
                regressed.append("grounding.unsupported_claim_ratio")

        return ComparisonReport(
            baseline_run_id=baseline.run_id,
            current_run_id=current.run_id,
            is_regression=len(regressed) > 0,
            regressed_metrics=regressed,
            improved_metrics=improved,
            deltas=deltas,
        )

