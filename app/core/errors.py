"""Custom exceptions and centralized error handling."""

import asyncio
from typing import Any, Dict, Optional
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.core.logging import get_logger
from app.observability.metrics import metrics

logger = get_logger(__name__)


class AppException(Exception):
    """Base application exception."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Optional[Dict[str, Any]] = None,
        error_code: str = "INTERNAL_ERROR",
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        self.error_code = error_code


class DatabaseConnectionError(AppException):
    """Raised when the database cannot be reached."""

    def __init__(self, message: str = "Database connection unavailable", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
            error_code="SERVICE_UNAVAILABLE",
        )


class DocumentNotFoundError(AppException):
    """Raised when a requested document does not exist."""

    def __init__(self, document_id: str):
        super().__init__(
            message=f"Document with ID '{document_id}' not found",
            status_code=status.HTTP_404_NOT_FOUND,
            details={"document_id": document_id},
            error_code="NOT_FOUND",
        )


class DuplicateDocumentError(AppException):
    """Raised when an identical document has already been ingested."""

    def __init__(self, file_hash: str, filename: str):
        super().__init__(
            message=f"Document '{filename}' already exists (hash: {file_hash[:8]}...)",
            status_code=status.HTTP_409_CONFLICT,
            details={"file_hash": file_hash, "filename": filename},
            error_code="CONFLICT",
        )


class UnsupportedFileTypeError(AppException):
    """Raised when an uploaded file type is not supported."""

    def __init__(self, extension: str, allowed: list):
        super().__init__(
            message=f"Unsupported file format '.{extension}'. Allowed: {', '.join(allowed)}",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            details={"extension": extension, "allowed": allowed},
            error_code="UNSUPPORTED_MEDIA_TYPE",
        )


class DocumentTooLargeError(AppException):
    """Raised when an uploaded document exceeds the configured maximum upload size."""

    def __init__(self, size_bytes: int, max_mb: int):
        size_mb = round(size_bytes / (1024 * 1024), 2)
        status_code = getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413)
        super().__init__(
            message=f"File size ({size_mb} MB) exceeds maximum permitted limit ({max_mb} MB)",
            status_code=status_code,
            details={"size_bytes": size_bytes, "size_mb": size_mb, "max_mb": max_mb},
            error_code="PAYLOAD_TOO_LARGE",
        )


class PayloadTooLargeError(AppException):
    """Raised when request payload or body exceeds server bounds."""

    def __init__(self, message: str = "Request payload exceeds size limit", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            details=details or {},
            error_code="PAYLOAD_TOO_LARGE",
        )


class InvalidDocumentError(AppException):
    """Raised when an uploaded file fails structural or safety validation."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details or {},
            error_code="INVALID_DOCUMENT",
        )


class DocumentExtractionError(AppException):
    """Raised when text extraction fails on a corrupted or unreadable document."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        status_code = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)
        super().__init__(
            message=message,
            status_code=status_code,
            details=details or {},
            error_code="INGESTION_FAILED",
        )


class DocumentProcessingError(AppException):
    """Raised when internal pipeline stages (cleaning, chunking, storage) fail."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
            error_code="INGESTION_FAILED",
        )


class EmbeddingError(AppException):
    """Raised when the embedding provider fails to load or generate vectors."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
            error_code="RETRIEVAL_FAILED",
        )


class RetrievalError(AppException):
    """Raised when vector, lexical, or hybrid retrieval fails."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
            error_code="RETRIEVAL_FAILED",
        )


class RerankingError(AppException):
    """Raised when the cross-encoder reranker fails to load, initialize, or execute inference."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
            error_code="RETRIEVAL_FAILED",
        )


class LLMGenerationError(AppException):
    """Raised when the LLM provider fails during inference, timeouts, or invalid configuration."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
            error_code="GENERATION_FAILED",
        )


class LLMProviderUnavailableError(AppException):
    """Raised when the configured LLM provider service cannot be reached or is not running."""

    def __init__(self, provider: str, message: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        msg = message or f"LLM provider service '{provider}' is unavailable or not responding."
        details_dict = details or {}
        details_dict["provider"] = provider
        super().__init__(
            message=msg,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details_dict,
            error_code="SERVICE_UNAVAILABLE",
        )


class VerificationError(AppException):
    """Raised when an unrecoverable failure occurs in citation or evidence verification."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
            error_code="VERIFICATION_FAILED",
        )


class ClaimExtractionError(VerificationError):
    """Raised when claim extraction fails or produces unparseable output."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message=message, details=details or {})


class QueryValidationError(AppException):
    """Raised when search query or parameters fail validation."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details or {},
            error_code="VALIDATION_ERROR",
        )


class InsufficientEvidenceError(AppException):
    """Raised when retrieval fails to produce sufficient grounding evidence."""

    def __init__(self, query: str):
        super().__init__(
            message="The available knowledge base does not contain sufficient information to answer the query.",
            status_code=status.HTTP_200_OK,  # 200 OK because refusal is a valid RAG outcome
            details={"query": query, "evidence_sufficient": False},
            error_code="INSUFFICIENT_EVIDENCE",
        )


class RateLimitExceededError(AppException):
    """Raised when client exceeds rate limit quotas."""

    def __init__(self, retry_after: int = 60, details: Optional[Dict[str, Any]] = None):
        det = details or {}
        det["retry_after"] = retry_after
        self.retry_after = retry_after
        super().__init__(
            message=f"Rate limit exceeded. Please retry after {retry_after} seconds.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details=det,
            error_code="RATE_LIMITED",
        )


class AuthenticationRequiredError(AppException):
    """Raised when authentication credentials are required but missing or invalid."""

    def __init__(self, message: str = "Authentication credentials required.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details or {},
            error_code="AUTHENTICATION_REQUIRED",
        )


class AuthorizationFailedError(AppException):
    """Raised when authenticated principal lacks permission for resource."""

    def __init__(self, message: str = "Access forbidden.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            details=details or {},
            error_code="AUTHORIZATION_FAILED",
        )


class RequestTimeoutError(AppException):
    """Raised when an operation exceeds the configured timeout."""

    def __init__(self, message: str = "Request execution timed out.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            details=details or {},
            error_code="GATEWAY_TIMEOUT",
        )


def _format_error_response(
    status_code: int,
    code: str,
    message: str,
    details: Optional[Dict[str, Any]] = None,
    error_type: Optional[str] = None,
    request: Optional[Request] = None,
    headers: Optional[Dict[str, str]] = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) if request else None
    if request:
        request.state.error_info = {
            "code": code,
            "type": error_type or code,
            "message": message,
        }
    metrics.errors_total.inc(labels={"component": error_type or "AppError", "error_code": code})
    
    resp_headers = dict(headers or {})
    if request_id:
        resp_headers["X-Request-ID"] = request_id

    content = {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "type": error_type or code,
        },
        "meta": {
            "request_id": request_id,
        },
    }
    return JSONResponse(
        status_code=status_code,
        content=content,
        headers=resp_headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register custom centralized exception handlers on the FastAPI application."""

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
        logger.error(
            f"AppException [{exc.error_code}]: {exc.message}",
            extra={"status_code": exc.status_code, "details": exc.details, "request_id": getattr(request.state, "request_id", None)},
        )
        headers = {}
        if isinstance(exc, RateLimitExceededError):
            headers["Retry-After"] = str(exc.retry_after)
        return _format_error_response(
            status_code=exc.status_code,
            code=exc.error_code,
            message=exc.message,
            details=exc.details,
            error_type=exc.__class__.__name__,
            request=request,
            headers=headers if headers else None,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        logger.warning(
            f"Validation error on {request.method} {request.url.path}: {len(errors)} issues",
            extra={"errors": errors, "request_id": getattr(request.state, "request_id", None)},
        )
        clean_errors = []
        for err in errors:
            loc = [str(x) for x in err.get("loc", [])]
            clean_errors.append({
                "field": ".".join(loc[1:]) if len(loc) > 1 else (loc[0] if loc else "unknown"),
                "message": err.get("msg", "Validation error"),
                "type": err.get("type", "value_error"),
            })
        return _format_error_response(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            code="VALIDATION_ERROR",
            message="Request validation failed. Please check your payload parameters.",
            details={"validation_errors": clean_errors},
            error_type="RequestValidationError",
            request=request,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        logger.warning(
            f"HTTPException {exc.status_code} on {request.method} {request.url.path}: {exc.detail}",
            extra={"status_code": exc.status_code, "request_id": getattr(request.state, "request_id", None)},
        )
        code_map = {
            400: "BAD_REQUEST",
            401: "AUTHENTICATION_REQUIRED",
            403: "AUTHORIZATION_FAILED",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            413: "PAYLOAD_TOO_LARGE",
            415: "UNSUPPORTED_MEDIA_TYPE",
            422: "VALIDATION_ERROR",
            429: "RATE_LIMITED",
            500: "INTERNAL_ERROR",
            502: "SERVICE_UNAVAILABLE",
            503: "SERVICE_UNAVAILABLE",
            504: "GATEWAY_TIMEOUT",
        }
        code = code_map.get(exc.status_code, "HTTP_ERROR")
        return _format_error_response(
            status_code=exc.status_code,
            code=code,
            message=str(exc.detail),
            details={},
            error_type="HTTPException",
            request=request,
        )

    @app.exception_handler(asyncio.TimeoutError)
    async def timeout_exception_handler(request: Request, exc: asyncio.TimeoutError) -> JSONResponse:
        logger.error(
            f"Operation timed out on {request.method} {request.url.path}",
            extra={"request_id": getattr(request.state, "request_id", None)},
        )
        return _format_error_response(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            code="GATEWAY_TIMEOUT",
            message="The request or an upstream service timed out.",
            details={},
            error_type="TimeoutError",
            request=request,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(f"Unhandled server exception: {str(exc)}")
        return _format_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_ERROR",
            message="An unexpected server error occurred. Please contact support or check server logs.",
            details={},
            error_type="InternalServerError",
            request=request,
        )


