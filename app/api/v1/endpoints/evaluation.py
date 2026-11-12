"""Evaluation benchmark API endpoints for triggering and retrieving evaluation runs."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth import AuthenticatedPrincipal, require_authenticated_user
from app.core.config import get_settings
from app.core.errors import AppException, DocumentNotFoundError
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.evaluation.dataset import EvaluationDataset
from app.evaluation.regression import RegressionChecker
from app.evaluation.reporting import EvaluationReporter
from app.evaluation.runner import EvaluationRunner
from app.evaluation.schemas import (
    EvaluationConfig,
    EvaluationMode,
    EvaluationReport,
    RegressionThresholds,
    RetrievalStrategy,
)

router = APIRouter(prefix="/evaluation", tags=["Evaluation & Benchmarks"])
settings = get_settings()


@router.post(
    "/run",
    response_model=EvaluationReport,
    status_code=status.HTTP_200_OK,
    summary="Trigger evaluation run",
    description="Execute an evaluation run across a designated dataset version and retrieval strategy.",
    dependencies=[Depends(rate_limit(tier="expensive"))],
)
async def trigger_evaluation_run(
    dataset_version: str = Query("v1", description="Dataset version (e.g. v1)"),
    mode: EvaluationMode = Query(EvaluationMode.RETRIEVAL_ONLY, description="Evaluation execution mode"),
    strategy: RetrievalStrategy = Query(RetrievalStrategy.RERANKED, description="Retrieval strategy to evaluate"),
    top_k: int = Query(5, ge=1, le=50, description="Top K candidates to evaluate"),
    candidate_k: int = Query(20, ge=1, le=100, description="Candidate pool size"),
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> EvaluationReport:
    """Execute evaluation benchmark and record structured metrics."""
    dataset_file = Path("evaluation/datasets") / f"rag_eval_{dataset_version}.jsonl"
    if not dataset_file.exists():
        raise AppException(
            message=f"Evaluation dataset '{dataset_version}' not found at {dataset_file}",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
        )

    dataset = EvaluationDataset.load_from_file(dataset_file)
    config = EvaluationConfig(
        dataset_version=dataset.version,
        mode=mode,
        retrieval_strategy=strategy,
        top_k=top_k,
        candidate_k=candidate_k,
        generation_enabled=(mode == EvaluationMode.FULL),
        verification_enabled=(mode == EvaluationMode.FULL),
    )

    runner = EvaluationRunner(db=db, config=config)
    report = await runner.run(dataset)

    # Perform regression threshold verification
    thresholds = RegressionThresholds()
    reg_result = RegressionChecker.check_thresholds(report, thresholds)
    report.regression_check = reg_result

    # Save output artifacts
    reports_dir = Path("evaluation/reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    EvaluationReporter.save_reports(report, reports_dir)

    return report


@router.get(
    "/reports",
    response_model=List[str],
    summary="List evaluation report archives",
    description="List all available generated JSON evaluation reports in evaluation/reports/.",
)
async def list_reports(
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> List[str]:
    """List available report archives."""
    reports_dir = Path("evaluation/reports")
    if not reports_dir.exists():
        return []
    return sorted([f.name for f in reports_dir.glob("*.json")], reverse=True)


@router.get(
    "/reports/{report_filename}",
    summary="Retrieve evaluation report details",
    description="Fetch the machine-readable JSON contents of a specific evaluation benchmark report.",
)
async def get_report_detail(
    report_filename: str,
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> Dict[str, Any]:
    """Retrieve full evaluation report payload."""
    # Prevent directory traversal attacks
    clean_name = Path(report_filename).name
    report_file = Path("evaluation/reports") / clean_name
    if not report_file.exists() or not clean_name.endswith(".json"):
        raise AppException(
            message=f"Report file '{clean_name}' not found",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
        )
    return json.loads(report_file.read_text(encoding="utf-8"))
