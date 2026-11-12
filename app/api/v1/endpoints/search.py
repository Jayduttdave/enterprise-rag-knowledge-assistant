"""Search and retrieval API endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth import AuthenticatedPrincipal, require_authenticated_user
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.schemas.retrieval import (
    HybridSearchRequest,
    HybridSearchResponse,
    LexicalSearchRequest,
    LexicalSearchResponse,
    RerankedSearchRequest,
    RerankedSearchResponse,
    VectorSearchRequest,
    VectorSearchResponse,
)
from app.services.retrieval.hybrid import HybridRetriever
from app.services.retrieval.lexical import LexicalRetriever
from app.services.retrieval.reranked import RerankedRetriever
from app.services.retrieval.vector import VectorRetriever

router = APIRouter(prefix="/search", tags=["Search & Retrieval"])
settings = get_settings()


@router.post(
    "/reranked",
    response_model=RerankedSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Cross-encoder reranked retrieval",
    description=(
        "Execute two-stage precision retrieval: First retrieves a deep candidate pool "
        "via hybrid search (pgvector semantic similarity + PostgreSQL tsvector full-text + RRF), "
        "then applies a cross-encoder model (e.g. cross-encoder/ms-marco-MiniLM-L-6-v2) to jointly "
        "score (query, chunk) pairs with full self-attention, returning high-precision top-k results."
    ),
    dependencies=[Depends(rate_limit(tier="expensive"))],
)
async def reranked_search(
    request: RerankedSearchRequest,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> RerankedSearchResponse:
    """Execute two-stage hybrid retrieval with cross-encoder precision reranking."""
    retriever = RerankedRetriever(db=db)
    return await retriever.search(
        query=request.query,
        top_k=request.top_k,
        document_id=request.document_id,
        candidate_k=request.candidate_k,
        rrf_k=request.rrf_k,
    )


@router.post(
    "/hybrid",
    response_model=HybridSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Hybrid retrieval with Reciprocal Rank Fusion",
    description=(
        "Execute hybrid retrieval combining dense semantic vector search (pgvector) "
        "and sparse lexical search (PostgreSQL tsvector) using Reciprocal Rank Fusion (RRF). "
        "Ranks candidates using 1-based rank reciprocals (1 / (rrf_k + rank)), balancing conceptual "
        "relevance and exact keyword/identifier matches without relying on raw score normalization."
    ),
    dependencies=[Depends(rate_limit(tier="default"))],
)
async def hybrid_search(
    request: HybridSearchRequest,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> HybridSearchResponse:
    """Execute hybrid retrieval combining vector and lexical search via Reciprocal Rank Fusion."""
    retriever = HybridRetriever(db=db)
    return await retriever.search(
        query=request.query,
        top_k=request.top_k,
        document_id=request.document_id,
        candidate_k=request.candidate_k,
        rrf_k=request.rrf_k,
    )


@router.post(
    "/lexical",
    response_model=LexicalSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Sparse lexical full-text retrieval",
    description=(
        "Execute sparse lexical full-text search against document chunks using PostgreSQL "
        "tsvector and GIN indexing. Safely parses query expressions using websearch_to_tsquery, "
        "matches exact terms and phrases, and ranks candidates using ts_rank_cd cover density."
    ),
    dependencies=[Depends(rate_limit(tier="default"))],
)
async def lexical_search(
    request: LexicalSearchRequest,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> LexicalSearchResponse:
    """Execute sparse lexical full-text search using PostgreSQL tsvector and GIN indexing."""
    retriever = LexicalRetriever(db=db)
    return await retriever.search(
        query=request.query,
        top_k=request.top_k,
        document_id=request.document_id,
        min_score=request.min_score,
    )


@router.post(
    "/vector",
    response_model=VectorSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Semantic vector retrieval",
    description=(
        "Execute dense semantic vector similarity retrieval against document chunks "
        "using pgvector and HNSW indexing. Generates a normalized query vector using "
        "the active embedding model and returns candidate chunks ranked by cosine similarity."
    ),
    dependencies=[Depends(rate_limit(tier="default"))],
)
async def vector_search(
    request: VectorSearchRequest,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> VectorSearchResponse:
    """Execute semantic vector similarity retrieval."""
    retriever = VectorRetriever(db=db)
    return await retriever.search(
        query=request.query,
        top_k=request.top_k,
        document_id=request.document_id,
        min_similarity=request.min_similarity,
    )


@router.post(
    "",
    response_model=VectorSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Search knowledge base",
    description=(
        "Primary search interface for the knowledge assistant. In Phase 4, executes "
        "semantic vector search. Will integrate sparse lexical and hybrid retrieval in subsequent phases."
    ),
    dependencies=[Depends(rate_limit(tier="default"))],
)
async def default_search(
    request: VectorSearchRequest,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> VectorSearchResponse:
    """Search the knowledge base (defaults to semantic vector retrieval in Phase 4)."""
    retriever = VectorRetriever(db=db)
    return await retriever.search(
        query=request.query,
        top_k=request.top_k,
        document_id=request.document_id,
        min_similarity=request.min_similarity,
    )
