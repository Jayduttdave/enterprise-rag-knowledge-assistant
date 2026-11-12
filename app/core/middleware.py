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

logger = get_logger(__name__)

SAFE_REQUEST_ID_REGEX = re.compile(r"^[a-zA-Z0-9_\-]{1,128}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware managing request correlation IDs, execution latency tracking,
    and structured access logging.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        raw_request_id = request.headers.get("X-Request-ID")
        if raw_request_id and SAFE_REQUEST_ID_REGEX.match(raw_request_id.strip()):
            request_id = raw_request_id.strip()
        else:
            request_id = str(uuid.uuid4())

        request.state.request_id = request_id
        start_time = time.perf_counter()

        response = await call_next(request)

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(duration_ms)

        # Structured access log for non-ping probes
        path = request.url.path
        if not path.endswith("/ping") and not path.endswith("/live"):
            logger.info(
                f"{request.method} {path} -> {response.status_code} ({duration_ms}ms)",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": path,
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
