"""Health check and readiness/liveness probe endpoints."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from app.core.config import get_settings
from app.database.session import check_db_health
from app.schemas.health import DatabaseHealthStatus, HealthCheckResponse

router = APIRouter(tags=["Health & Diagnostics"])
settings = get_settings()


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
    "/ping",
    summary="Lightweight liveness probe",
    description="Returns immediate 200 OK for load balancers and orchestrator liveness checks.",
)
async def ping() -> dict:
    """Lightweight ping probe."""
    return {"status": "ok", "app": settings.APP_NAME}

