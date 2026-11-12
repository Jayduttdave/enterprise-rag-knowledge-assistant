"""Health check, readiness, liveness, and service metadata endpoints."""

import sys
import time
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from app.core.config import get_settings
from app.database.session import check_db_health
from app.schemas.health import (
    DatabaseHealthStatus,
    HealthCheckResponse,
    LivenessResponse,
    ReadinessResponse,
    ServiceInfoResponse,
)

router = APIRouter(tags=["Health & Diagnostics"])
settings = get_settings()
_process_start_time = time.monotonic()


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    summary="Comprehensive system health check",
    description="Probes API readiness, tests database query latency, and verifies pgvector extension status.",
)
async def get_health() -> JSONResponse:
    """Comprehensive health check probe."""
    db_health = await check_db_health()

    is_db_healthy = db_health["status"] == "healthy"
    overall_status = "healthy" if is_db_healthy else "degraded"
    http_status = status.HTTP_200_OK if is_db_healthy else status.HTTP_503_SERVICE_UNAVAILABLE

    response_payload = HealthCheckResponse(
        status=overall_status,
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        database=DatabaseHealthStatus(**db_health),
        services={
            "api": "healthy",
            "database": db_health["status"],
            "embeddings": f"{settings.EMBEDDING_PROVIDER}:{settings.EMBEDDING_MODEL}",
            "llm": f"{settings.LLM_PROVIDER}:{settings.LLM_MODEL}",
        },
    )

    return JSONResponse(
        status_code=http_status,
        content=response_payload.model_dump(mode="json"),
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Application readiness probe",
    description="Evaluates critical traffic-serving dependencies (PostgreSQL + pgvector). Returns 200 if ready, 503 if unavailable.",
)
async def get_readiness() -> JSONResponse:
    """Fast readiness probe for orchestrators and ingress load balancers."""
    db_health = await check_db_health()
    is_ready = db_health["status"] == "healthy"

    checks = {
        "database": "ok" if is_ready else "error",
        "vector_store": "ok" if db_health.get("pgvector_installed") else "unavailable",
    }
    status_code = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    resp = ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        service=settings.APP_NAME,
        checks=checks,
    )
    return JSONResponse(status_code=status_code, content=resp.model_dump(mode="json"))


@router.get(
    "/live",
    response_model=LivenessResponse,
    summary="Application liveness probe",
    description="Fast process liveness check. Does not execute expensive downstream dependency queries.",
)
async def get_liveness() -> LivenessResponse:
    """Lightweight liveness probe answering whether the worker process is alive."""
    uptime = round(time.monotonic() - _process_start_time, 2)
    return LivenessResponse(
        status="alive",
        service=settings.APP_NAME,
        uptime_seconds=uptime,
    )


@router.get(
    "/ping",
    summary="Lightweight ping probe",
    description="Returns immediate 200 OK for load balancers and orchestrator liveness checks.",
)
async def ping() -> dict:
    """Lightweight ping probe."""
    return {"status": "ok", "app": settings.APP_NAME}


@router.get(
    "/info",
    response_model=ServiceInfoResponse,
    summary="Service metadata and capabilities",
    description="Exposes safe application version, runtime configuration, and feature flags. Excludes credentials.",
)
async def get_service_info() -> ServiceInfoResponse:
    """Exposes public service metadata without secrets."""
    return ServiceInfoResponse(
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        api_version="v1",
        environment=settings.ENVIRONMENT,
        embedding_model=f"{settings.EMBEDDING_PROVIDER}:{settings.EMBEDDING_MODEL}",
        llm_provider=f"{settings.LLM_PROVIDER}:{settings.LLM_MODEL}",
        features={
            "hybrid_search": True,
            "cross_encoder_reranking": settings.RERANKER_ENABLED,
            "grounded_generation": settings.LLM_ENABLED,
            "evidence_verification": settings.VERIFICATION_ENABLED,
            "auth_enforced": settings.AUTH_ENABLED,
            "rate_limiting": settings.RATE_LIMIT_ENABLED,
        },
    )

