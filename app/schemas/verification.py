"""Pydantic domain models and schemas for citation and evidence verification."""

from enum import Enum
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, Field, model_validator
from app.schemas.rag import SourceMetadata, TokenUsage


class ClaimStatus(str, Enum):
    """Evaluation status of an individual propositional claim against retrieved evidence."""

    SUPPORTED = "supported"
    PARTIALLY_SUPPORTED = "partially_supported"
    UNSUPPORTED = "unsupported"
    UNVERIFIABLE = "unverifiable"
    CONTRADICTED = "contradicted"


class EvidenceType(str, Enum):
    """Categorization of evidence relation to a specific claim."""

    SUPPORTING = "supporting"
    PARTIAL = "partial"
    CONTRADICTORY = "contradictory"


class OverallVerificationStatus(str, Enum):
    """Deterministic overall verification classification across all extracted claims."""

    VERIFIED = "verified"
    PARTIALLY_VERIFIED = "partially_verified"
    UNVERIFIED = "unverified"
    UNVERIFIABLE = "unverifiable"
    CONTRADICTED = "contradicted"


class EvidenceReference(BaseModel):
    """Validated evidence excerpt mapped from an authentic retrieved chunk."""

    source_id: str = Field(..., description="Source identifier label (e.g., 'S1', 'S2')")
    chunk_id: uuid.UUID = Field(..., description="Unique UUID of the retrieved chunk providing evidence")
    document_id: uuid.UUID = Field(..., description="UUID of the parent document")
    excerpt: str = Field(..., description="Exact or closely bounded textual excerpt from the chunk content")
    evidence_type: EvidenceType = Field(..., description="Relationship of evidence to the claim")
    start_offset: Optional[int] = Field(None, description="Character start offset within chunk content if resolved")
    end_offset: Optional[int] = Field(None, description="Character end offset within chunk content if resolved")
    relevance_score: Optional[float] = Field(None, description="Retrieval or cross-encoder rerank score")

    model_config = {"from_attributes": True}


class Claim(BaseModel):
    """Factual claim extracted from the answer with evidence verification details."""

    claim_id: str = Field(..., description="Deterministic claim identifier (e.g. 'C1', 'C2')")
    text: str = Field(..., description="Factual or propositional claim text extracted from the answer")
    source_ids: List[str] = Field(
        default_factory=list,
        description="List of retrieved source IDs cited or verified for this claim",
    )
    status: ClaimStatus = Field(..., description="Empirical verification status against retrieved evidence")
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Verifier confidence score in the range [0.0, 1.0]",
    )
    rationale: str = Field(..., description="Explanation of verification decision based on retrieved text")
    evidence: List[EvidenceReference] = Field(
        default_factory=list,
        description="Structured evidence passages from actual retrieved chunks supporting/refuting this claim",
    )


class VerificationSummary(BaseModel):
    """Aggregate counts of claim verification statuses."""

    total_claims: int = Field(default=0, ge=0, description="Total number of evidence-requiring claims analyzed")
    supported: int = Field(default=0, ge=0, description="Number of fully supported claims")
    partially_supported: int = Field(default=0, ge=0, description="Number of partially supported claims")
    unsupported: int = Field(default=0, ge=0, description="Number of unsupported claims")
    unverifiable: int = Field(default=0, ge=0, description="Number of unverifiable claims due to missing context")
    contradicted: int = Field(default=0, ge=0, description="Number of claims directly contradicted by retrieved text")


class VerificationResult(BaseModel):
    """Structured report of citation validation, claim verification, and contradiction detection."""

    status: OverallVerificationStatus = Field(
        ...,
        description="Deterministic overall status: verified, partially_verified, unverified, or contradicted",
    )
    citation_coverage: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Fraction of claims backed by valid retrieved evidence (claims_with_valid_evidence / total_claims)",
    )
    claims: List[Claim] = Field(default_factory=list, description="List of all extracted and verified claims")
    summary: VerificationSummary = Field(..., description="Summary counts of claim verification outcomes")
    invalid_citations: List[str] = Field(
        default_factory=list,
        description="Source identifiers cited by the LLM that do not exist in the retrieved sources (e.g., ['S99'])",
    )
    latency_ms: float = Field(default=0.0, description="Total verification pipeline latency in milliseconds")
    claim_extraction_latency_ms: Optional[float] = Field(
        None, description="Time spent extracting factual claims in milliseconds"
    )
    citation_parsing_latency_ms: Optional[float] = Field(
        None, description="Time spent parsing and normalizing citations in milliseconds"
    )
    evidence_verification_latency_ms: Optional[float] = Field(
        None, description="Time spent evaluating evidence support in milliseconds"
    )
    contradiction_detection_latency_ms: Optional[float] = Field(
        None, description="Time spent evaluating inter-source and claim contradictions in milliseconds"
    )
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional verification diagnostics")


class VerifiedAskRequest(BaseModel):
    """Request payload for verified enterprise question answering."""

    query: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="User question to be answered using knowledge base evidence",
    )
    question: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Alternative field name for user question",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Maximum number of reranked evidence chunks to include in context window (1-100)",
    )
    candidate_k: Optional[int] = Field(
        default=None,
        ge=1,
        le=100,
        description="Number of candidate chunks to retrieve from hybrid search before reranking (default: 20)",
    )
    document_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Optional document UUID to scope retrieval strictly to a single document",
    )
    temperature: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=2.0,
        description="Optional generation temperature override (default: 0.0 for deterministic factual RAG)",
    )
    verify: bool = Field(
        default=True,
        description="Whether to execute independent citation and evidence verification",
    )

    @model_validator(mode="before")
    @classmethod
    def resolve_query_or_question(cls, data: Any) -> Any:
        if isinstance(data, dict):
            q = data.get("query") or data.get("question")
            if not q or not str(q).strip():
                raise ValueError("Search query cannot be empty or contain only whitespace.")
            data["query"] = str(q).strip()
        return data


class VerifiedAskResponse(BaseModel):
    """Grounded answer response with independent citation and evidence verification."""

    query: str = Field(..., description="The user question answered")
    answer: str = Field(..., description="Synthesized grounded answer or explicit refusal")
    evidence_sufficient: bool = Field(
        ...,
        description="True if context contained sufficient evidence to answer; False if question was refused",
    )
    verification: Optional[VerificationResult] = Field(
        None,
        description="Independent evidence verification report across extracted claims",
    )
    sources: List[SourceMetadata] = Field(
        default_factory=list,
        description="Ranked list of evidence source chunks provided in context",
    )
    provider: str = Field(..., description="LLM provider service utilized (e.g. 'ollama', 'openai', 'mock')")
    model: str = Field(..., description="LLM model identifier used for generation")
    latency_ms: float = Field(..., description="Total end-to-end latency (retrieval + generation + verification) in ms")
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
    verification_latency_ms: Optional[float] = Field(
        None,
        description="Time spent executing independent citation and evidence verification in milliseconds",
    )
    token_usage: Optional[TokenUsage] = Field(
        None,
        description="Token consumption telemetry if provided by the model backend",
    )
