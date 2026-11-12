"""Grounded enterprise question answering API endpoint."""

import asyncio
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth import AuthenticatedPrincipal, require_authenticated_user
from app.core.config import get_settings
from app.core.errors import RequestTimeoutError
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.schemas.rag import AskRequest, AskResponse
from app.schemas.verification import VerifiedAskRequest, VerifiedAskResponse
from app.services.generation.rag import RAGGenerator
from app.services.verification.orchestrator import VerificationOrchestrator

router = APIRouter(tags=["Grounded Q&A / RAG"])
settings = get_settings()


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
    dependencies=[Depends(rate_limit(tier="expensive"))],
)
async def ask_question(
    request: AskRequest,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> AskResponse:
    """Execute grounded question answering using retrieved knowledge base evidence."""
    generator = RAGGenerator(db=db)
    try:
        return await asyncio.wait_for(
            generator.answer(
                query=request.query,
                top_k=request.top_k,
                candidate_k=request.candidate_k,
                document_id=request.document_id,
                temperature=request.temperature,
            ),
            timeout=settings.API_REQUEST_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        raise RequestTimeoutError(f"Grounded generation timed out after {settings.API_REQUEST_TIMEOUT_SECONDS}s") from exc


@router.post(
    "/ask/verified",
    response_model=VerifiedAskResponse,
    status_code=status.HTTP_200_OK,
    summary="Verified enterprise question answering with independent citation checks",
    description=(
        "Execute end-to-end grounded RAG with independent citation and evidence verification. "
        "Retrieves precision evidence candidates via hybrid search and cross-encoder reranking, "
        "generates a grounded answer, extracts claims, validates citations against authentic retrieved "
        "chunks, evaluates factual support, checks for contradictions, and computes citation coverage."
    ),
    dependencies=[Depends(rate_limit(tier="expensive"))],
)
async def ask_question_verified(
    request: VerifiedAskRequest,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> VerifiedAskResponse:
    """Execute grounded question answering with independent evidence verification."""
    generator = RAGGenerator(db=db)
    query_text = request.query or request.question or ""

    try:
        ask_resp = await asyncio.wait_for(
            generator.answer(
                query=query_text,
                top_k=request.top_k,
                candidate_k=request.candidate_k,
                document_id=request.document_id,
                temperature=request.temperature,
            ),
            timeout=settings.API_REQUEST_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        raise RequestTimeoutError(f"Grounded generation timed out after {settings.API_REQUEST_TIMEOUT_SECONDS}s") from exc

    verification_res = None
    verification_ms = 0.0

    if request.verify:
        orchestrator = VerificationOrchestrator()
        try:
            verification_res = await asyncio.wait_for(
                orchestrator.verify(
                    query=ask_resp.query,
                    answer=ask_resp.answer,
                    evidence_sufficient=ask_resp.evidence_sufficient,
                    sources=ask_resp.sources,
                ),
                timeout=settings.VERIFICATION_TIMEOUT_SECONDS,
            )
            verification_ms = verification_res.latency_ms
        except Exception:
            # Verification failure should not take down the grounded answer; verification remains None
            pass

    total_latency_ms = round(ask_resp.latency_ms + verification_ms, 2)

    return VerifiedAskResponse(
        query=ask_resp.query,
        answer=ask_resp.answer,
        evidence_sufficient=ask_resp.evidence_sufficient,
        verification=verification_res,
        sources=ask_resp.sources,
        provider=ask_resp.provider,
        model=ask_resp.model,
        latency_ms=total_latency_ms,
        retrieval_latency_ms=ask_resp.retrieval_latency_ms,
        context_assembly_latency_ms=ask_resp.context_assembly_latency_ms,
        generation_latency_ms=ask_resp.generation_latency_ms,
        verification_latency_ms=verification_ms,
        token_usage=ask_resp.token_usage,
    )
