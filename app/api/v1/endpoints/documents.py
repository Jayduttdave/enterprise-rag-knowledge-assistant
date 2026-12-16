"""Document ingestion and lifecycle management API endpoints."""

from typing import Optional
import uuid
from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth import AuthenticatedPrincipal, require_authenticated_user
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.observability.events import EventName, log_event
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentUploadResponse,
)
from app.services.document_service import DocumentService

logger = get_logger(__name__)
router = APIRouter(prefix="/documents", tags=["Documents & Ingestion"])
settings = get_settings()


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and ingest a document",
    description=(
        "Upload a PDF, DOCX, or TXT file for validation, text extraction, intelligent chunking, "
        "and metadata persistence. Duplicate files are detected and rejected via SHA256 hashing."
    ),
    dependencies=[Depends(rate_limit(tier="expensive"))],
)
@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and ingest a document (legacy alias)",
    description="Upload a document file (backward-compatible alias for POST /api/v1/documents).",
    include_in_schema=False,
    dependencies=[Depends(rate_limit(tier="expensive"))],
)
async def upload_document(
    file: UploadFile = File(..., description="Document file to upload (PDF, DOCX, TXT)"),
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> DocumentUploadResponse:
    """Upload and process a document file."""
    file_bytes = await file.read()
    orig_name = file.filename or "uploaded_file"
    log_event(
        logger=logger,
        event_name=EventName.DOCUMENT_UPLOADED,
        message=f"Document upload initiated: {orig_name} ({len(file_bytes)} bytes)",
        extra={"file_name": orig_name, "size_bytes": len(file_bytes)},
    )
    service = DocumentService(db)
    res = await service.ingest_document(
        file_bytes=file_bytes,
        original_filename=orig_name,
    )
    log_event(
        logger=logger,
        event_name=EventName.DOCUMENT_INGESTION_COMPLETED,
        message=f"Document ingestion completed: {res.document_id} ({res.chunk_count} chunks)",
        extra={"document_id": str(res.document_id), "chunk_count": res.chunk_count},
    )
    return res


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List ingested documents",
    description="Retrieve paginated list of all ingested documents with total chunk counts.",
    dependencies=[Depends(rate_limit(tier="default"))],
)
async def list_documents(
    skip: int = Query(0, ge=0, description="Offset: number of documents to skip"),
    limit: int = Query(50, ge=1, le=100, description="Limit: max documents to return"),
    page: Optional[int] = Query(None, ge=1, description="Alternative 1-indexed page number"),
    page_size: Optional[int] = Query(None, ge=1, le=100, description="Alternative page size"),
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> DocumentListResponse:
    """List documents with pagination."""
    effective_limit = page_size if page_size is not None else limit
    if page is not None:
        effective_skip = (page - 1) * effective_limit
    else:
        effective_skip = skip

    service = DocumentService(db)
    return await service.list_documents(skip=effective_skip, limit=effective_limit)


@router.get(
    "/{document_id}",
    response_model=DocumentDetailResponse,
    summary="Get document details",
    description="Retrieve detailed metadata, ingestion state, and statistics for a specific document.",
    dependencies=[
        Depends(rate_limit(max_requests=settings.RATE_LIMIT_DEFAULT_REQUESTS, window_seconds=settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS))
    ],
)
async def get_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> DocumentDetailResponse:
    """Get document details by UUID."""
    service = DocumentService(db)
    return await service.get_document(document_id)


@router.delete(
    "/{document_id}",
    summary="Delete a document",
    description="Permanently delete a document and cascade delete all associated chunks and ingestion jobs.",
    dependencies=[
        Depends(rate_limit(max_requests=settings.RATE_LIMIT_DEFAULT_REQUESTS, window_seconds=settings.RATE_LIMIT_DEFAULT_WINDOW_SECONDS))
    ],
)
async def delete_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict:
    """Delete a document by UUID."""
    service = DocumentService(db)
    await service.delete_document(document_id)
    log_event(
        logger=logger,
        event_name=EventName.DOCUMENT_DELETED,
        message=f"Document deleted: {document_id}",
        extra={"document_id": str(document_id)},
    )
    return {
        "success": True,
        "message": f"Document '{document_id}' and all associated chunks were successfully deleted.",
    }
