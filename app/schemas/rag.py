"""Pydantic schemas for grounded RAG generation, evidence sources, and ask requests."""

from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, Field, field_validator


class SourceMetadata(BaseModel):
    """Metadata describing an individual retrieved evidence source passage."""

    source_id: str = Field(..., description="Deterministic source label (e.g., 'S1', 'S2') mapped in prompt")
    chunk_id: uuid.UUID = Field(..., description="Unique UUID of the retrieved chunk")
    document_id: uuid.UUID = Field(..., description="UUID of the parent document")
    document_filename: str = Field(..., description="Filename of the parent document")
    content: str = Field(..., description="Chunk content text used as evidence")
    page_number: Optional[int] = Field(None, description="1-indexed source document page number if available")
    chunk_index: int = Field(..., description="0-indexed position of chunk within the document")
    token_count: int = Field(default=0, description="Estimated token count of the chunk content")
    rerank_score: Optional[float] = Field(None, description="Cross-encoder relevance logit score")
    rrf_score: Optional[float] = Field(None, description="Historical Reciprocal Rank Fusion score")
    vector_rank: Optional[int] = Field(None, description="1-based dense vector search rank position")
    lexical_rank: Optional[int] = Field(None, description="1-based sparse lexical search rank position")
    sources: List[str] = Field(default_factory=list, description="Retrieval sources: ['vector'], ['lexical'], etc.")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Arbitrary chunk-level metadata")

    model_config = {"from_attributes": True}


class TokenUsage(BaseModel):
    """Token consumption telemetry reported by the LLM provider."""

    prompt_tokens: Optional[int] = Field(None, description="Tokens evaluated in prompt/context")
    completion_tokens: Optional[int] = Field(None, description="Tokens generated in output completion")
    total_tokens: Optional[int] = Field(None, description="Total tokens consumed")


class AskRequest(BaseModel):
    """Request payload for grounded enterprise question answering."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="User question to be answered using knowledge base evidence",
        examples=["What is the company's SEV-1 incident escalation protocol?"],
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Maximum number of reranked evidence chunks to include in context window (1-100)",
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
        description="Optional document UUID to scope retrieval strictly to a single document",
        examples=[None],
    )
    temperature: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=2.0,
        description="Optional generation temperature override (default: 0.0 for deterministic factual RAG)",
        examples=[0.0],
    )

    @field_validator("query")
    @classmethod
    def validate_query_not_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Search query cannot be empty or contain only whitespace.")
        return stripped


class AskResponse(BaseModel):
    """Grounded answer response with source provenance and latency telemetry."""

    query: str = Field(..., description="The user question answered")
    answer: str = Field(..., description="Synthesized grounded answer or explicit refusal")
    evidence_sufficient: bool = Field(
        ...,
        description="True if context contained sufficient evidence to answer; False if question was refused",
    )
    sources: List[SourceMetadata] = Field(
        default_factory=list,
        description="Ranked list of evidence source chunks provided in context",
    )
    provider: str = Field(..., description="LLM provider service utilized (e.g. 'ollama', 'openai', 'mock')")
    model: str = Field(..., description="LLM model identifier used for generation")
    latency_ms: float = Field(..., description="Total end-to-end RAG pipeline latency in milliseconds")
    retrieval_latency_ms: Optional[float] = Field(
        None,
        description="Time spent in hybrid retrieval and cross-encoder reranking in milliseconds",
    )
    context_assembly_latency_ms: Optional[float] = Field(
        None,
        description="Time spent preparing and bounding context evidence in milliseconds",
    )
    generation_latency_ms: Optional[float] = Field(
        None,
        description="Time spent executing LLM model generation in milliseconds",
    )
    token_usage: Optional[TokenUsage] = Field(
        None,
        description="Token consumption telemetry if provided by the model backend",
    )

