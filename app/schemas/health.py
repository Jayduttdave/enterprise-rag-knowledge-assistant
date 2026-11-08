"""Health check response schemas."""

from datetime import datetime, timezone
from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel, Field


class DatabaseHealthStatus(BaseModel):
    """Detailed health status of the primary database."""

    status: Literal["healthy", "unhealthy"]
    latency_ms: float
    database: str
    pgvector_installed: bool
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

