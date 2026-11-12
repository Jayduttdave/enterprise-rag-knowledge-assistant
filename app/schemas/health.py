"""Health check response schemas."""

from datetime import datetime, timezone
from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel, Field


class DatabaseHealthStatus(BaseModel):
    """Detailed health status of the primary database."""

    status: Literal["healthy", "unhealthy"]
    latency_ms: Optional[float] = 0.0
    database: Optional[str] = "PostgreSQL"
    pgvector_installed: bool = False
    error: Optional[str] = None


class HealthCheckResponse(BaseModel):
    """System-wide health probe response schema."""

    status: Literal["healthy", "degraded", "unhealthy"]
    app_name: str
    version: str
    environment: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    database: DatabaseHealthStatus
    services: Dict[str, str] = Field(
        default_factory=lambda: {
            "api": "healthy",
            "embeddings": "configured",
            "llm": "configured",
        }
    )


class ReadinessResponse(BaseModel):
    """Readiness probe response indicating traffic-serving capacity."""

    status: Literal["ready", "not_ready"]
    service: str
    checks: Dict[str, str]
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LivenessResponse(BaseModel):
    """Lightweight liveness probe response."""

    status: Literal["alive"]
    service: str
    uptime_seconds: float


class ServiceInfoResponse(BaseModel):
    """Public service metadata and configuration description."""

    app_name: str
    version: str
    api_version: str
    environment: str
    embedding_model: str
    llm_provider: str
    features: Dict[str, bool]


