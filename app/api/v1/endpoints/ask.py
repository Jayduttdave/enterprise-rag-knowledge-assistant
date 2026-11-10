"""Grounded enterprise question answering API endpoint."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.session import get_db
from app.schemas.rag import AskRequest, AskResponse
from app.services.generation.rag import RAGGenerator

router = APIRouter(tags=["Grounded Q&A / RAG"])


@router.post(
    "/ask",
    response_model=AskResponse,
    status_code=status.HTTP_200_OK,
    summary="Grounded enterprise question answering",
    description=(
        "Execute end-to-end grounded RAG: Retrieves precision evidence candidates "
        "via hybrid search and cross-encoder reranking, bounds context within token budgets, "
        "enforces prompt injection defenses, and generates an answer strictly grounded in retrieved "
        "enterprise documentation. Returns an explicit refusal if evidence is insufficient."
    ),
)
async def ask_question(
    request: AskRequest,
    db: AsyncSession = Depends(get_db),
) -> AskResponse:
    """Execute grounded question answering using retrieved knowledge base evidence."""
    generator = RAGGenerator(db=db)
    return await generator.answer(
        query=request.query,
        top_k=request.top_k,
        candidate_k=request.candidate_k,
        document_id=request.document_id,
        temperature=request.temperature,
    )

