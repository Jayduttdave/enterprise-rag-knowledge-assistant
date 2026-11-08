"""Document ingestion and lifecycle management API endpoints."""

import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.session import get_db
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentUploadResponse,
)
from app.services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["Documents & Ingestion"])


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and ingest a document",
    description=(
        "Upload a PDF, DOCX, or TXT file for validation, text extraction, intelligent chunking, "
        "and metadata persistence. Duplicate files are detected and rejected via SHA256 hashing."
    ),
)
async def upload_document(
    file: UploadFile = File(..., description="Document file to upload (PDF, DOCX, TXT)"),
    db: AsyncSession = Depends(get_db),
) -> DocumentUploadResponse:
    """Upload and process a document file."""
    file_bytes = await file.read()
    service = DocumentService(db)
    return await service.ingest_document(
        file_bytes=file_bytes,
        original_filename=file.filename or "uploaded_file",
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List ingested documents",
    description="Retrieve paginated list of all ingested documents with total chunk counts.",
)
async def list_documents(
    skip: int = Query(0, ge=0, description="Number of documents to skip"),
    limit: int = Query(50, ge=1, le=100, description="Max documents to return"),
    db: AsyncSession = Depends(get_db),
) -> DocumentListResponse:
    """List documents with pagination."""
    service = DocumentService(db)
    return await service.list_documents(skip=skip, limit=limit)


@router.get(
    "/{document_id}",
    response_model=DocumentDetailResponse,
    summary="Get document details",
    description="Retrieve detailed metadata, ingestion state, and statistics for a specific document.",
)
async def get_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailResponse:
    """Get document details by UUID."""
    service = DocumentService(db)
    return await service.get_document(document_id)


@router.delete(
    "/{document_id}",
    summary="Delete a document",
    description="Permanently delete a document and cascade delete all associated chunks and ingestion jobs.",
)
async def delete_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete a document by UUID."""
    service = DocumentService(db)
    await service.delete_document(document_id)
    return {
        "success": True,
        "message": f"Document '{document_id}' and all associated chunks were successfully deleted.",
    }

