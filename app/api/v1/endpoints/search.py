"""Search and retrieval API endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.session import get_db
from app.schemas.retrieval import (
    LexicalSearchRequest,
    LexicalSearchResponse,
    VectorSearchRequest,
    VectorSearchResponse,
)
from app.services.retrieval.lexical import LexicalRetriever
from app.services.retrieval.vector import VectorRetriever

router = APIRouter(prefix="/search", tags=["Search & Retrieval"])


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
)
async def lexical_search(
    request: LexicalSearchRequest,
    db: AsyncSession = Depends(get_db),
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
)
async def vector_search(
    request: VectorSearchRequest,
    db: AsyncSession = Depends(get_db),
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
)
async def default_search(
    request: VectorSearchRequest,
    db: AsyncSession = Depends(get_db),
) -> VectorSearchResponse:
    """Search the knowledge base (defaults to semantic vector retrieval in Phase 4)."""
    retriever = VectorRetriever(db=db)
    return await retriever.search(
        query=request.query,
        top_k=request.top_k,
        document_id=request.document_id,
        min_similarity=request.min_similarity,
    )
