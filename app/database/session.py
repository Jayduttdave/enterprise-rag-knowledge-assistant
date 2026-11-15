"""Database session management, async engine lifecycle, and health checks."""

import time
from typing import Any, AsyncGenerator, Dict
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics

logger = get_logger(__name__)

settings = get_settings()

# Engine creation with connection pooling
engine: AsyncEngine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_size=settings.DATABASE_POOL_SIZE,
    max_overflow=settings.DATABASE_MAX_OVERFLOW,
    pool_timeout=settings.DATABASE_POOL_TIMEOUT,
    pool_recycle=settings.DATABASE_POOL_RECYCLE,
    pool_pre_ping=True,  # Automatically verify connections before checkout
)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_db_health() -> Dict[str, Any]:
    """Probe database connectivity, measure query latency, and verify pgvector extension."""
    start_time = time.perf_counter()
    result = {
        "status": "unhealthy",
        "latency_ms": 0.0,
        "database": "PostgreSQL",
        "pgvector_installed": False,
        "error": None,
    }

    try:
        async with AsyncSessionLocal() as session:
            # 1. Test basic connectivity
            await session.execute(text("SELECT 1;"))
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            result["latency_ms"] = latency_ms

            # 2. Check pgvector extension status
            ext_check = await session.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector';")
            )
            has_vector = ext_check.scalar_one_or_none() is not None
            result["pgvector_installed"] = has_vector
            result["status"] = "healthy"
            metrics.database_connected.set(1.0)
            metrics.database_operations_total.inc(labels={"operation": "health_check", "status": "success"})
            metrics.database_duration_seconds.observe(latency_ms / 1000.0, labels={"operation": "ping"})

    except Exception as exc:
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        result["latency_ms"] = latency_ms
        result["error"] = str(exc)
        metrics.database_connected.set(0.0)
        metrics.database_operations_total.inc(labels={"operation": "health_check", "status": "failure"})
        metrics.database_duration_seconds.observe(latency_ms / 1000.0, labels={"operation": "ping"})
        metrics.errors_total.inc(labels={"component": "Database", "error_code": "DB_CONNECTION_ERROR"})
        log_event(
            logger=logger,
            event_name=EventName.DATABASE_ERROR,
            message=f"Database health check failed ({latency_ms}ms): {exc}",
            level=30,  # WARNING
            extra={"latency_ms": latency_ms, "error": str(exc)},
        )

    return result

