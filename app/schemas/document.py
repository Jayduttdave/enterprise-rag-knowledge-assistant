"""Pydantic schemas for Document management and ingestion endpoints."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DocumentChunkResponse(BaseModel):
    """Schema representing an individual stored chunk."""

    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    content: str
    page_number: Optional[int] = None
    token_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class IngestionJobResponse(BaseModel):
    """Schema representing an ingestion execution record."""

    id: uuid.UUID
    status: str
    total_chunks: int
    error_message: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentResponse(BaseModel):
    """Schema representing basic document metadata in list views."""

    id: uuid.UUID
    filename: str
    original_filename: str
    file_type: str
    file_size_bytes: int
    status: str
    total_chunks: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentDetailResponse(BaseModel):
    """Schema representing detailed document metadata and ingestion statistics."""

    id: uuid.UUID
    filename: str
    original_filename: str
    file_type: str
    file_size_bytes: int
    file_hash_sha256: str
    status: str
    total_chunks: int = 0
    page_count: Optional[int] = None
    doc_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    latest_job: Optional[IngestionJobResponse] = None

    model_config = {"from_attributes": True}


class DocumentListResponse(BaseModel):
    """Schema representing paginated list of ingested documents."""

    documents: List[DocumentResponse]
    total_count: int
    skip: int = 0
    limit: int = 50
    page: int = 1
    page_size: int = 50
    has_more: bool = False


class DocumentUploadResponse(BaseModel):
    """Response returned upon successful document upload and chunking."""

    document_id: uuid.UUID
    filename: str
    file_type: str
    status: str
    page_count: int
    chunk_count: int
    ingestion_duration_ms: float
    message: str

