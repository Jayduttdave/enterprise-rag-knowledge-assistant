"""Main FastAPI application entry point."""

import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.api.v1.endpoints import health
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.database.session import check_db_health, engine

settings = get_settings()
setup_logging(log_level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
logger = get_logger("enterprise_rag.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifecycle context handling startup checks and graceful shutdown."""
    logger.info(
        f"Starting {settings.APP_NAME} v{settings.APP_VERSION} "
        f"[env={settings.ENVIRONMENT}, debug={settings.DEBUG}]"
    )

    # Startup database connection probe
    db_check = await check_db_health()
    if db_check["status"] == "healthy":
        pgvector_msg = "enabled" if db_check["pgvector_installed"] else "NOT DETECTED (run CREATE EXTENSION vector;)"
        logger.info(f"Database connected successfully in {db_check['latency_ms']}ms. pgvector: {pgvector_msg}")
    else:
        logger.warning(f"Database connection offline at startup: {db_check['error']}")

    yield

    # Graceful shutdown: release connection pool resources
    logger.info("Shutting down application, disposing database engine pool...")
    await engine.dispose()
    logger.info("Application shutdown complete.")


# FastAPI Application instance
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Production-grade Enterprise RAG Knowledge Assistant with Hybrid Retrieval "
        "(Dense Vector + Sparse BM25), Cross-Encoder Reranking, Grounded Citations, "
        "and Rigorous Evidence Validation."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# CORS Middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    """Middleware attaching request UUID and tracking execution duration."""
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id

    start_time = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = str(duration_ms)

    # Log request outcome if not a repetitive health probe
    if not request.url.path.endswith("/ping"):
        logger.info(
            f"{request.method} {request.url.path} -> {response.status_code} ({duration_ms}ms)",
            extra={
                "request_id": request_id,
                "duration_ms": duration_ms,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
            },
        )

    return response


# Register centralized exception handlers
register_exception_handlers(app)

# Mount API routers
app.include_router(api_router, prefix=settings.API_V1_PREFIX)
# Expose direct /health and /ping at root for standard platform probes
app.include_router(health.router)


@app.get("/", tags=["Root"], summary="Application information & documentation index")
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
            "api_prefix": settings.API_V1_PREFIX,
        }
    )

