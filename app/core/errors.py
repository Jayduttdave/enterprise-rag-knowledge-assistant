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

