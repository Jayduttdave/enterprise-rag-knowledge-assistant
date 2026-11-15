"""Production API middleware: Request ID correlation, security headers, and payload bounding."""

import re
import time
import uuid
from typing import Callable
from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import get_settings
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics
from app.observability.tracing import (
    RequestTrace,
    set_current_request_id,
    trace_buffer,
)

logger = get_logger(__name__)

SAFE_REQUEST_ID_REGEX = re.compile(r"^[a-zA-Z0-9_\-]{1,128}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware managing request correlation IDs, execution latency tracking,
    Prometheus metrics, trace recording, and structured access logging.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        raw_request_id = request.headers.get("X-Request-ID")
        if raw_request_id and SAFE_REQUEST_ID_REGEX.match(raw_request_id.strip()):
            request_id = raw_request_id.strip()
        else:
            request_id = str(uuid.uuid4())

        request.state.request_id = request_id
        set_current_request_id(request_id)
        start_time = time.perf_counter()

        settings = get_settings()
        if settings.METRICS_ENABLED:
            metrics.active_requests.inc()

        try:
            response = await call_next(request)
        except Exception as exc:
            # Re-raise to let exception handlers format the error response
            raise exc
        finally:
            if settings.METRICS_ENABLED:
                metrics.active_requests.dec()

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        duration_sec = duration_ms / 1000.0
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(duration_ms)

        # Normalize route template for bounded metric cardinality (e.g. /api/v1/documents/{id})
        route_obj = request.scope.get("route")
        safe_route = getattr(route_obj, "path", request.url.path) if route_obj else request.url.path

        # Record metrics if enabled
        if settings.METRICS_ENABLED:
            metrics.requests_total.inc(
                amount=1.0,
                labels={
                    "method": request.method,
                    "route": safe_route,
                    "status": str(response.status_code),
                },
            )
            metrics.request_duration_seconds.observe(
                value=duration_sec,
                labels={"route": safe_route},
            )

        # Record to bounded trace buffer
        if settings.TRACING_ENABLED:
            stage_latencies = getattr(request.state, "stage_latencies", {})
            rag_metadata = getattr(request.state, "rag_metadata", {})
            error_info = getattr(request.state, "error_info", None)

            trace_buffer.record(
                RequestTrace(
                    request_id=request_id,
                    method=request.method,
                    route=request.url.path,
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                    stage_latencies=stage_latencies,
                    rag_metadata=rag_metadata,
                    error=error_info,
                )
            )

        # Structured access logging for non-probe endpoints
        path = request.url.path
        if not path.endswith("/ping") and not path.endswith("/live"):
            is_failure = response.status_code >= 400
            event_name = EventName.REQUEST_FAILED if is_failure else EventName.REQUEST_COMPLETED
            log_level = 30 if is_failure else 20  # WARNING if failure, else INFO

            log_event(
                logger=logger,
                event_name=event_name,
                message=f"{request.method} {path} -> {response.status_code} ({duration_ms}ms)",
                level=log_level,
                extra={
                    "method": request.method,
                    "route": path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )

        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware injecting security and privacy response headers."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        settings = get_settings()

        if settings.SECURITY_HEADERS_ENABLED:
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["X-XSS-Protection"] = "1; mode=block"
            response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"

        return response


class PayloadLimitMiddleware(BaseHTTPMiddleware):
    """
    Middleware protecting the API against oversized JSON request bodies.
    
    Multipart file uploads are handled and bounded by the document ingestion pipeline.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        settings = get_settings()
        content_type = request.headers.get("content-type", "")

        # Only inspect non-multipart requests (JSON payloads)
        if "multipart/form-data" not in content_type:
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    length_bytes = int(content_length)
                    if length_bytes > settings.MAX_JSON_PAYLOAD_BYTES:
                        req_id = getattr(request.state, "request_id", str(uuid.uuid4()))
                        max_mb = round(settings.MAX_JSON_PAYLOAD_BYTES / (1024 * 1024), 2)
                        actual_mb = round(length_bytes / (1024 * 1024), 2)
                        logger.warning(
                            f"Rejected oversized request body ({actual_mb} MB > {max_mb} MB allowed) "
                            f"on {request.method} {request.url.path}",
                            extra={"request_id": req_id, "length_bytes": length_bytes},
                        )
                        return JSONResponse(
                            status_code=getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413),
                            content={
                                "success": False,
                                "error": {
                                    "code": "PAYLOAD_TOO_LARGE",
                                    "message": f"Request body ({actual_mb} MB) exceeds maximum permitted limit ({max_mb} MB).",
                                    "details": {
                                        "actual_bytes": length_bytes,
                                        "max_bytes": settings.MAX_JSON_PAYLOAD_BYTES,
                                    },
                                    "type": "PayloadTooLargeError",
                                },
                                "meta": {
                                    "request_id": req_id,
                                },
                            },
                            headers={"X-Request-ID": req_id},
                        )
                except ValueError:
                    pass

        return await call_next(request)
