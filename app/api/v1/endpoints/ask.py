"""Grounded enterprise question answering API endpoint."""

import asyncio
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth import AuthenticatedPrincipal, require_authenticated_user
from app.core.config import get_settings
from app.core.errors import RequestTimeoutError
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics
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
    raw_req: Request,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> AskResponse:
    """Execute grounded question answering using retrieved knowledge base evidence."""
    generator = RAGGenerator(db=db)
    try:
        resp = await asyncio.wait_for(
            generator.answer(
                query=request.query,
                top_k=request.top_k,
                candidate_k=request.candidate_k,
                document_id=request.document_id,
                temperature=request.temperature,
            ),
            timeout=settings.API_REQUEST_TIMEOUT_SECONDS,
        )
        raw_req.state.stage_latencies = {
            "retrieval_ms": resp.retrieval_latency_ms,
            "context_assembly_ms": resp.context_assembly_latency_ms,
            "generation_ms": resp.generation_latency_ms,
            "total_ms": resp.latency_ms,
        }
        raw_req.state.rag_metadata = {
            "provider": resp.provider,
            "model": resp.model,
            "sources_count": len(resp.sources),
            "evidence_sufficient": resp.evidence_sufficient,
        }
        return resp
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
    raw_req: Request,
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

            # Record verification telemetry metrics
            metrics.verification_duration_seconds.observe(verification_ms / 1000.0)
            for c in verification_res.claims or []:
                c_status = getattr(c, "status", "unknown").lower()
                metrics.claims_total.inc(labels={"status": c_status})
            for cit in getattr(verification_res, "citation_validations", []) or []:
                is_valid = "valid" if getattr(cit, "is_valid", False) else "invalid"
                metrics.citations_total.inc(labels={"validity": is_valid})
            if getattr(verification_res, "contradictions", None):
                metrics.contradictions_total.inc(amount=float(len(verification_res.contradictions)))
            elif getattr(verification_res, "status", "") == "CONTRADICTED":
                metrics.contradictions_total.inc(amount=1.0)
        except Exception:
            # Verification failure should not take down the grounded answer; verification remains None
            pass

    total_latency_ms = round(ask_resp.latency_ms + verification_ms, 2)

    raw_req.state.stage_latencies = {
        "retrieval_ms": ask_resp.retrieval_latency_ms,
        "context_assembly_ms": ask_resp.context_assembly_latency_ms,
        "generation_ms": ask_resp.generation_latency_ms,
        "verification_ms": verification_ms,
        "total_ms": total_latency_ms,
    }
    raw_req.state.rag_metadata = {
        "provider": ask_resp.provider,
        "model": ask_resp.model,
        "sources_count": len(ask_resp.sources),
        "evidence_sufficient": ask_resp.evidence_sufficient,
        "verified": verification_res is not None,
    }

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
