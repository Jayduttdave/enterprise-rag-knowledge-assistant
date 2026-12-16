"""
Standardized operational event names and structured event emission helpers.
"""

from typing import Any, Dict, Optional
import logging
from app.observability.redaction import redact_sensitive_data
from app.observability.tracing import get_current_request_id


class EventName:
    """Stable operational event names for structured log analysis."""

    # HTTP Request Lifecycle
    REQUEST_STARTED = "request.started"
    REQUEST_COMPLETED = "request.completed"
    REQUEST_FAILED = "request.failed"

    # Document Lifecycle
    DOCUMENT_UPLOADED = "document.uploaded"
    DOCUMENT_INGESTION_COMPLETED = "document.ingestion.completed"
    DOCUMENT_INGESTION_FAILED = "document.ingestion.failed"
    DOCUMENT_DELETED = "document.deleted"

    # Retrieval Engine
    RETRIEVAL_STARTED = "retrieval.started"
    RETRIEVAL_COMPLETED = "retrieval.completed"
    RETRIEVAL_FAILED = "retrieval.failed"
    RERANKING_STARTED = "reranking.started"
    RERANKING_COMPLETED = "reranking.completed"

    # Grounded Generation
    GENERATION_STARTED = "generation.started"
    GENERATION_COMPLETED = "generation.completed"

    # Evidence Verification
    VERIFICATION_STARTED = "verification.started"
    VERIFICATION_COMPLETED = "verification.completed"

    # Evaluation
    EVALUATION_STARTED = "evaluation.started"
    EVALUATION_COMPLETED = "evaluation.completed"

    # Security & Gateway
    RATE_LIMIT_EXCEEDED = "rate_limit.exceeded"
    AUTHENTICATION_FAILED = "authentication.failed"

    # Infrastructure & Errors
    DATABASE_ERROR = "database.error"
    DATABASE_HEALTH_CHECKED = "database.health_checked"
    EXTERNAL_PROVIDER_ERROR = "external_provider.error"


LOG_RECORD_RESERVED = {
    "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
    "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
    "created", "msecs", "relativeCreated", "thread", "threadName",
    "processName", "process", "message", "asctime", "taskName",
}


def log_event(
    logger: logging.Logger,
    event_name: str,
    message: str,
    level: int = logging.INFO,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Log a structured event record with automatic request ID correlation,
    sensitive data redaction, and stable event naming.
    """
    payload: Dict[str, Any] = {
        "event": event_name,
    }

    req_id = get_current_request_id()
    if req_id:
        payload["request_id"] = req_id

    if extra:
        sanitized_extra = redact_sensitive_data(extra)
        if isinstance(sanitized_extra, dict):
            for k, v in sanitized_extra.items():
                target_key = f"evt_{k}" if k in LOG_RECORD_RESERVED else k
                payload[target_key] = v

    logger.log(level, message, extra=payload)

