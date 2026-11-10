"""Custom exceptions and centralized error handling."""

from typing import Any, Dict, Optional
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from app.core.logging import get_logger

logger = get_logger(__name__)


class AppException(Exception):
    """Base application exception."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class DatabaseConnectionError(AppException):
    """Raised when the database cannot be reached."""

    def __init__(self, message: str = "Database connection unavailable", details: Optional[Dict[str, Any]] = None):
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE, details=details)


class DocumentNotFoundError(AppException):
    """Raised when a requested document does not exist."""

    def __init__(self, document_id: str):
        super().__init__(
            message=f"Document with ID '{document_id}' not found",
            status_code=status.HTTP_404_NOT_FOUND,
            details={"document_id": document_id},
        )


class DuplicateDocumentError(AppException):
    """Raised when an identical document has already been ingested."""

    def __init__(self, file_hash: str, filename: str):
        super().__init__(
            message=f"Document '{filename}' already exists (hash: {file_hash[:8]}...)",
            status_code=status.HTTP_409_CONFLICT,
            details={"file_hash": file_hash, "filename": filename},
        )


class UnsupportedFileTypeError(AppException):
    """Raised when an uploaded file type is not supported."""

    def __init__(self, extension: str, allowed: list):
        super().__init__(
            message=f"Unsupported file format '.{extension}'. Allowed: {', '.join(allowed)}",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            details={"extension": extension, "allowed": allowed},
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
        )


class InvalidDocumentError(AppException):
    """Raised when an uploaded file fails structural or safety validation."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details or {},
        )


class DocumentExtractionError(AppException):
    """Raised when text extraction fails on a corrupted or unreadable document."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        status_code = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)
        super().__init__(
            message=message,
            status_code=status_code,
            details=details or {},
        )


class DocumentProcessingError(AppException):
    """Raised when internal pipeline stages (cleaning, chunking, storage) fail."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
        )


class EmbeddingError(AppException):
    """Raised when the embedding provider fails to load or generate vectors."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
        )


class RerankingError(AppException):
    """Raised when the cross-encoder reranker fails to load, initialize, or execute inference."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
        )


class LLMGenerationError(AppException):
    """Raised when the LLM provider fails during inference, timeouts, or invalid configuration."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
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
        )


class VerificationError(AppException):
    """Raised when an unrecoverable failure occurs in citation or evidence verification."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details or {},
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
        )


class InsufficientEvidenceError(AppException):
    """Raised when retrieval fails to produce sufficient grounding evidence."""

    def __init__(self, query: str):
        super().__init__(
            message="The available knowledge base does not contain sufficient information to answer the query.",
            status_code=status.HTTP_200_OK,  # 200 OK because refusal is a valid RAG outcome
            details={"query": query, "evidence_sufficient": False},
        )


def register_exception_handlers(app: FastAPI) -> None:
    """Register custom exception handlers on the FastAPI application."""

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
        logger.error(
            f"AppException: {exc.message}",
            extra={"status_code": exc.status_code, "details": exc.details},
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "type": exc.__class__.__name__,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(f"Unhandled server exception: {str(exc)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "type": "InternalServerError",
                    "message": "An unexpected server error occurred.",
                    "details": {},
                }
            },
        )

