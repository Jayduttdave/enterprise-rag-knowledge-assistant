"""Search and retrieval API endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.session import get_db
from app.schemas.retrieval import VectorSearchRequest, VectorSearchResponse
from app.services.retrieval.vector import VectorRetriever

router = APIRouter(prefix="/search", tags=["Search & Retrieval"])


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
