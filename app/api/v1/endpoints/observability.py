"""
Observability and Telemetry API Endpoints.

Exposes:
- GET /api/v1/observability/telemetry: Live operational metrics snapshot.
- GET /api/v1/observability/traces: Bounded recent request traces for debugging.
- GET /api/v1/observability/traces/{request_id}: Trace timeline for a specific request ID.
- POST /api/v1/observability/reset: Reset in-memory telemetry (for test isolation).
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.core.auth import AuthenticatedPrincipal, require_authenticated_user
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.observability.metrics import metrics
from app.observability.tracing import trace_buffer

router = APIRouter(prefix="/observability", tags=["Observability & Telemetry"])
settings = get_settings()


@router.get(
    "/telemetry",
    summary="Get operational telemetry snapshot",
    description=(
        "Returns aggregated live application and RAG pipeline telemetry, including traffic volume, "
        "P50/P95 latency percentiles, stage breakdowns, retrieval strategy comparisons, "
        "evidence quality metrics, error summaries, and database health."
    ),
    dependencies=[Depends(rate_limit(tier="default"))],
)
async def get_telemetry_snapshot(
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> Dict[str, Any]:
    """Retrieve structured operational telemetry snapshot."""
    return metrics.get_telemetry_snapshot()


@router.get(
    "/traces",
    summary="List recent request execution traces",
    description="Returns recent request traces from the bounded in-memory trace buffer (safe metadata only).",
    dependencies=[Depends(rate_limit(tier="default"))],
)
async def list_recent_traces(
    limit: int = Query(50, ge=1, le=100, description="Max traces to retrieve"),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> List[Dict[str, Any]]:
    """Retrieve recent bounded request execution traces."""
    return trace_buffer.get_recent(limit=limit)


@router.get(
    "/traces/{request_id}",
    summary="Get execution trace by Request ID",
    description="Retrieve the exact stage timeline, latencies, and metadata for a specific request correlation ID.",
    dependencies=[Depends(rate_limit(tier="default"))],
)
async def get_trace_by_id(
    request_id: str,
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> Dict[str, Any]:
    """Look up a request execution trace by correlation ID."""
    trace = trace_buffer.get_by_id(request_id)
    if not trace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Request trace with ID '{request_id}' not found in active trace buffer.",
        )
    return trace


@router.post(
    "/reset",
    summary="Reset telemetry counters and trace buffer",
    description="Resets all in-memory metrics and clears the trace buffer. Intended for testing.",
    dependencies=[Depends(rate_limit(tier="expensive"))],
)
async def reset_telemetry(
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> Dict[str, str]:
    """Reset telemetry counters and trace buffer."""
    metrics.reset()
    trace_buffer.clear()
    return {"status": "telemetry_reset_successful"}

