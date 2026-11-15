"""Main FastAPI application entry point."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from app.api.v1.endpoints import health
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.core.middleware import (
    PayloadLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from app.database.session import check_db_health, engine
from app.observability.metrics import metrics

settings = get_settings()
setup_logging(log_level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
logger = get_logger("enterprise_rag.main")


def validate_startup_configuration() -> None:
    """Validate critical startup configuration and fail-fast on invalid parameters."""
    if not settings.DATABASE_URL:
        raise ValueError("Critical configuration failure: DATABASE_URL is not set.")

    if settings.EMBEDDING_DIMENSION <= 0:
        raise ValueError(f"Invalid EMBEDDING_DIMENSION: {settings.EMBEDDING_DIMENSION}")

    if settings.AUTH_ENABLED and not settings.API_KEYS:
        # In production, authentication cannot be enabled with zero configured keys
        if settings.is_production:
            raise ValueError("Critical security failure: AUTH_ENABLED=true but no API_KEYS configured.")
        logger.warning("AUTH_ENABLED=true but API_KEYS list is empty. Authenticated requests will be rejected.")

    logger.info(
        f"Startup configuration validated [environment={settings.ENVIRONMENT}, "
        f"auth={settings.AUTH_ENABLED}, rate_limit={settings.RATE_LIMIT_ENABLED}]"
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifecycle context handling startup checks, validation, and graceful shutdown."""
    logger.info(
        f"Starting {settings.APP_NAME} v{settings.APP_VERSION} "
        f"[env={settings.ENVIRONMENT}, debug={settings.DEBUG}]"
    )

    # 1. Startup configuration validation
    validate_startup_configuration()

    # 2. Database connection probe
    db_check = await check_db_health()
    if db_check["status"] == "healthy":
        pgvector_msg = "enabled" if db_check["pgvector_installed"] else "NOT DETECTED (run CREATE EXTENSION vector;)"
        logger.info(f"Database connected successfully in {db_check['latency_ms']}ms. pgvector: {pgvector_msg}")
    else:
        logger.warning(f"Database connection offline at startup: {db_check['error']}")

    yield

    # 3. Graceful shutdown: release database connection pool and worker resources
    logger.info("Shutting down application, disposing database engine pool...")
    await engine.dispose()
    logger.info("Application shutdown complete.")


# FastAPI Application instance
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Production-grade Enterprise RAG Knowledge Assistant with Hybrid Retrieval "
        "(Dense Vector + Sparse Lexical tsvector), Cross-Encoder Reranking, Grounded Citations, "
        "and Rigorous Evidence Validation."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# Register centralized exception handlers
register_exception_handlers(app)

# Middleware Stack (executed outer-to-inner: RequestContext -> SecurityHeaders -> PayloadLimit -> CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(PayloadLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestContextMiddleware)

# Mount API v1 router under /api/v1
app.include_router(api_router, prefix=settings.API_V1_PREFIX)

# Expose direct /health, /ready, /live, and /ping at root for standard orchestrator probes
app.include_router(health.router)


@app.get(
    "/metrics",
    tags=["Observability & Telemetry"],
    summary="Prometheus metrics exposition endpoint",
    description="Exposes live system, request, retrieval, generation, verification, and database metrics in Prometheus exposition format.",
    response_class=PlainTextResponse,
)
async def get_prometheus_metrics() -> PlainTextResponse:
    """Prometheus exposition format scrape endpoint."""
    return PlainTextResponse(
        content=metrics.to_prometheus_format(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@app.get("/", tags=["System Metadata"], summary="Application information & documentation index")
async def root() -> JSONResponse:
    """Root metadata endpoint."""
    return JSONResponse(
        content={
            "app_name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "status": "online",
            "environment": settings.ENVIRONMENT,
            "docs": "/docs",
            "openapi": "/openapi.json",
            "health": "/health",
            "ready": "/ready",
            "live": "/live",
            "metrics": "/metrics",
            "api_prefix": settings.API_V1_PREFIX,
        }
    )
