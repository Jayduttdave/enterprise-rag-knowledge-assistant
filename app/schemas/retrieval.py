"""Pydantic schemas for vector and lexical retrieval."""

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
    """Response payload containing ranked vector retrieval candidates and performance telemetry."""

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


# ==============================================================================
# Sparse Lexical / PostgreSQL Full-Text Search Schemas (Phase 5)
# ==============================================================================


class LexicalSearchRequest(BaseModel):
    """Request payload for sparse lexical / PostgreSQL full-text search."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Keyword or exact phrase query text for lexical matching",
        examples=["CVE-2026-12345 'PostgreSQL 16'"],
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
    min_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Optional minimum ts_rank_cd score threshold (>= 0.0). If None, no threshold is applied.",
        examples=[0.1],
    )

    @field_validator("query")
    @classmethod
    def validate_query_not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Search query cannot be empty or contain only whitespace.")
        return stripped


class LexicalSearchResult(BaseModel):
    """Individual retrieved chunk candidate ranked by lexical relevance (ts_rank_cd)."""

    chunk_id: uuid.UUID = Field(..., description="Unique UUID of the retrieved chunk")
    document_id: uuid.UUID = Field(..., description="UUID of the parent document")
    document_filename: str = Field(..., description="Original or sanitized filename of parent document")
    content: str = Field(..., description="Cleaned chunk text content")
    page_number: Optional[int] = Field(None, description="1-indexed source document page number if available")
    chunk_index: int = Field(..., description="0-indexed position of chunk within the document")
    token_count: int = Field(default=0, description="Estimated token count of chunk content")
    score: float = Field(
        ...,
        description="PostgreSQL ts_rank_cd cover-density ranking score (>= 0.0). Higher indicates greater lexical proximity and frequency.",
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


class LexicalSearchResponse(BaseModel):
    """Response payload containing ranked lexical retrieval candidates and performance telemetry."""

    query: str = Field(..., description="The original search query executed")
    total_results: int = Field(..., description="Count of retrieved chunks matching criteria")
    results: List[LexicalSearchResult] = Field(default_factory=list, description="Ranked list of chunk candidates")
    latency_ms: float = Field(..., description="Total retrieval latency in milliseconds")
    database_latency_ms: Optional[float] = Field(
        None,
        description="Time spent executing full-text query against database in milliseconds",
    )


# ==============================================================================
# Hybrid Retrieval + Reciprocal Rank Fusion (RRF) Schemas (Phase 6)
# ==============================================================================


class HybridSearchRequest(BaseModel):
    """Request payload for hybrid retrieval combining vector and lexical search with RRF."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Search query text for hybrid retrieval",
        examples=["PostgreSQL 16 HNSW index tuning"],
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Maximum number of fused candidates to return (1-100)",
        examples=[5],
    )
    document_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Optional document UUID to scope retrieval to a specific document",
        examples=[None],
    )
    candidate_k: Optional[int] = Field(
        default=None,
        ge=1,
        le=100,
        description="Number of candidate chunks to retrieve from each retriever before fusion (default: 20)",
        examples=[20],
    )
    rrf_k: Optional[int] = Field(
        default=None,
        ge=1,
        le=1000,
        description="Reciprocal Rank Fusion smoothing parameter k (default: 60)",
        examples=[60],
    )

    @field_validator("query")
    @classmethod
    def validate_query_not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Search query cannot be empty or contain only whitespace.")
        return stripped


class HybridSearchResult(BaseModel):
    """Individual candidate chunk ranked via Reciprocal Rank Fusion (RRF)."""

    chunk_id: uuid.UUID = Field(..., description="Unique UUID of the retrieved chunk")
    document_id: uuid.UUID = Field(..., description="UUID of the parent document")
    document_filename: str = Field(..., description="Original or sanitized filename of parent document")
    content: str = Field(..., description="Cleaned chunk text content")
    page_number: Optional[int] = Field(None, description="1-indexed source document page number if available")
    chunk_index: int = Field(..., description="0-indexed position of chunk within the document")
    token_count: int = Field(default=0, description="Estimated token count of chunk content")
    score: float = Field(
        ...,
        description="Final Reciprocal Rank Fusion score (RRF(d) = SUM(1 / (k + rank))). Higher indicates stronger fused relevance.",
    )
    rrf_score: float = Field(
        ...,
        description="Reciprocal Rank Fusion score identical to score for explicit provenance.",
    )
    vector_rank: Optional[int] = Field(
        None,
        description="1-based rank position in dense vector retrieval results (None if not retrieved by vector search).",
    )
    lexical_rank: Optional[int] = Field(
        None,
        description="1-based rank position in sparse lexical retrieval results (None if not retrieved by lexical search).",
    )
    vector_score: Optional[float] = Field(
        None,
        description="Original cosine similarity score from dense vector search (informational only; not used in RRF calculation).",
    )
    lexical_score: Optional[float] = Field(
        None,
        description="Original ts_rank_cd score from sparse lexical search (informational only; not used in RRF calculation).",
    )
    sources: List[str] = Field(
        default_factory=list,
        description="Retrieval sources that identified this candidate: ['vector'], ['lexical'], or ['vector', 'lexical'].",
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


class HybridSearchResponse(BaseModel):
    """Response payload containing fused hybrid retrieval candidates and execution telemetry."""

    query: str = Field(..., description="The original search query executed")
    total_results: int = Field(..., description="Count of fused chunks returned")
    results: List[HybridSearchResult] = Field(default_factory=list, description="Ranked list of fused candidates")
    latency_ms: float = Field(..., description="Total hybrid retrieval latency in milliseconds")
    vector_latency_ms: Optional[float] = Field(
        None,
        description="Time spent executing vector retrieval in milliseconds",
    )
    lexical_latency_ms: Optional[float] = Field(
        None,
        description="Time spent executing lexical retrieval in milliseconds",
    )
    fusion_latency_ms: Optional[float] = Field(
        None,
        description="Time spent computing Reciprocal Rank Fusion and sorting in milliseconds",
    )


# ==============================================================================
# Cross-Encoder Reranking Schemas (Phase 7)
# ==============================================================================


class RerankedSearchRequest(BaseModel):
    """Request payload for hybrid retrieval with cross-encoder reranking."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Search query text for hybrid retrieval and cross-encoder reranking",
        examples=["How does PostgreSQL HNSW indexing work?"],
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Maximum number of reranked candidates to return in final context (1-100)",
        examples=[5],
    )
    candidate_k: Optional[int] = Field(
        default=None,
        ge=1,
        le=100,
        description="Number of candidate chunks to retrieve from hybrid search before reranking (default: 20)",
        examples=[20],
    )
    document_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Optional document UUID to scope retrieval to a specific document",
        examples=[None],
    )
    rrf_k: Optional[int] = Field(
        default=None,
        ge=1,
        le=1000,
        description="Reciprocal Rank Fusion smoothing parameter k used in the candidate generation phase (default: 60)",
        examples=[60],
    )

    @field_validator("query")
    @classmethod
    def validate_query_not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Search query cannot be empty or contain only whitespace.")
        return stripped


class RerankedSearchResult(BaseModel):
    """Individual candidate chunk reranked via a cross-encoder model."""

    chunk_id: uuid.UUID = Field(..., description="Unique UUID of the retrieved chunk")
    document_id: uuid.UUID = Field(..., description="UUID of the parent document")
    document_filename: str = Field(..., description="Original or sanitized filename of parent document")
    content: str = Field(..., description="Cleaned chunk text content")
    page_number: Optional[int] = Field(None, description="1-indexed source document page number if available")
    chunk_index: int = Field(..., description="0-indexed position of chunk within the document")
    token_count: int = Field(default=0, description="Estimated token count of chunk content")
    score: float = Field(
        ...,
        description="Final relevance score produced by the cross-encoder reranker. Higher indicates stronger relevance.",
    )
    rerank_score: float = Field(
        ...,
        description="Raw output score from the cross-encoder model evaluating the (query, chunk) pair jointly.",
    )
    rrf_score: Optional[float] = Field(
        None,
        description="Historical Reciprocal Rank Fusion score from the candidate generation stage.",
    )
    vector_rank: Optional[int] = Field(
        None,
        description="Historical 1-based rank position in dense vector retrieval results (None if not in vector candidates).",
    )
    lexical_rank: Optional[int] = Field(
        None,
        description="Historical 1-based rank position in sparse lexical retrieval results (None if not in lexical candidates).",
    )
    vector_score: Optional[float] = Field(
        None,
        description="Original cosine similarity score from dense vector search (informational only).",
    )
    lexical_score: Optional[float] = Field(
        None,
        description="Original ts_rank_cd score from sparse lexical search (informational only).",
    )
    sources: List[str] = Field(
        default_factory=list,
        description="Retrieval sources that identified this candidate: ['vector'], ['lexical'], or ['vector', 'lexical'].",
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


class RerankedSearchResponse(BaseModel):
    """Response payload containing cross-encoder reranked results and execution telemetry."""

    query: str = Field(..., description="The original search query executed")
    total_results: int = Field(..., description="Count of reranked candidates returned")
    results: List[RerankedSearchResult] = Field(default_factory=list, description="Ranked list of reranked candidates")
    latency_ms: float = Field(..., description="Total end-to-end retrieval and reranking latency in milliseconds")
    hybrid_latency_ms: Optional[float] = Field(
        None,
        description="Time spent generating hybrid retrieval candidates (vector + lexical + RRF) in milliseconds",
    )
    reranker_latency_ms: Optional[float] = Field(
        None,
        description="Time spent executing cross-encoder pair scoring and sorting in milliseconds",
    )
    candidate_count: Optional[int] = Field(
        None,
        description="Count of hybrid candidates evaluated by the cross-encoder model before top-k truncation",
    )
