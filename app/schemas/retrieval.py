"""Pydantic schemas for vector similarity retrieval."""

import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, computed_field, field_validator


class VectorSearchRequest(BaseModel):
    """Request payload for semantic vector search."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Natural language search query text",
        examples=["What is the company's return and refund policy?"],
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Maximum number of candidate chunks to retrieve (1-100)",
        examples=[5],
    )
    document_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Optional document UUID to scope retrieval to a specific document",
        examples=[None],
    )
    min_similarity: Optional[float] = Field(
        default=None,
        ge=-1.0,
        le=1.0,
        description="Optional minimum cosine similarity threshold [-1.0, 1.0]. If None, no threshold is applied.",
        examples=[0.5],
    )

    @field_validator("query")
    @classmethod
    def validate_query_not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Search query cannot be empty or contain only whitespace.")
        return stripped


class VectorSearchResult(BaseModel):
    """Individual retrieved chunk candidate ranked by semantic similarity."""

    chunk_id: uuid.UUID = Field(..., description="Unique UUID of the retrieved chunk")
    document_id: uuid.UUID = Field(..., description="UUID of the parent document")
    document_filename: str = Field(..., description="Original or sanitized filename of parent document")
    content: str = Field(..., description="Cleaned chunk text content")
    page_number: Optional[int] = Field(None, description="1-indexed source document page number if available")
    chunk_index: int = Field(..., description="0-indexed position of chunk within the document")
    token_count: int = Field(default=0, description="Estimated token count of chunk content")
    score: float = Field(
        ...,
        description="Cosine similarity score in range [-1.0, 1.0], where 1.0 indicates identical direction. Derived as 1.0 - distance.",
    )
    distance: float = Field(
        ...,
        description="Raw pgvector cosine distance (<=> operator) in range [0.0, 2.0], where 0.0 indicates identical vectors.",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Arbitrary chunk-level metadata including headers or structural markers",
    )

    model_config = {"from_attributes": True}

    @computed_field
    @property
    def text(self) -> str:
        """Alias for content providing consistent interface for downstream consumers."""
        return self.content


class VectorSearchResponse(BaseModel):
    """Response payload containing ranked retrieval candidates and performance telemetry."""

    query: str = Field(..., description="The original search query executed")
    total_results: int = Field(..., description="Count of retrieved chunks matching criteria")
    results: List[VectorSearchResult] = Field(default_factory=list, description="Ranked list of chunk candidates")
    latency_ms: float = Field(..., description="Total retrieval latency in milliseconds")
    query_embedding_latency_ms: Optional[float] = Field(
        None,
        description="Time spent generating dense vector embedding for query in milliseconds",
    )
    database_latency_ms: Optional[float] = Field(
        None,
        description="Time spent executing vector similarity query against database in milliseconds",
    )
