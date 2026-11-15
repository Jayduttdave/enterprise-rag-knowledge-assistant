"""RAG Generation Orchestrator coordinating retrieval, context assembly, and grounded generation."""

import time
from typing import Optional
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.errors import QueryValidationError
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics
from app.schemas.rag import AskResponse, TokenUsage
from app.services.generation.base import BaseLLMProvider
from app.services.generation.context import ContextAssembler
from app.services.generation.factory import get_llm_provider
from app.services.generation.prompts import (
    DEFAULT_REFUSAL_RESPONSE,
    GROUNDING_SYSTEM_PROMPT,
    build_user_prompt,
    is_refusal_response,
)
from app.services.retrieval.reranked import RerankedRetriever

logger = get_logger(__name__)


class RAGGenerator:
    """
    Enterprise Grounded Retrieval-Augmented Generation coordinator.
    
    Integrates:
    1. Precision retrieval: RerankedRetriever (pgvector + tsvector -> RRF -> Cross-Encoder).
    2. Zero-evidence short-circuiting: Refusal without invoking LLM when no evidence is found.
    3. Context assembly: Budget-enforced formatted evidence blocks.
    4. Prompt injection defense: Treating retrieved documents strictly as passive data.
    5. Grounded LLM generation: Direct answering or explicit refusal.
    """

    def __init__(
        self,
        db: AsyncSession,
        reranked_retriever: Optional[RerankedRetriever] = None,
        context_assembler: Optional[ContextAssembler] = None,
        llm_provider: Optional[BaseLLMProvider] = None,
        default_top_k: Optional[int] = None,
        default_candidate_k: Optional[int] = None,
    ):
        self._db = db
        settings = get_settings()
        self._retriever = reranked_retriever or RerankedRetriever(db=db)
        self._context_assembler = context_assembler or ContextAssembler()
        self._llm_provider = llm_provider or get_llm_provider()
        self._default_top_k = default_top_k or settings.LLM_MAX_CONTEXT_CHUNKS
        self._default_candidate_k = default_candidate_k or settings.RERANKER_CANDIDATE_K

    def _validate_inputs(
        self,
        query: str,
        top_k: int,
        candidate_k: int,
    ) -> str:
        """Validate input parameters and return sanitized query string."""
        if not isinstance(query, str):
            raise QueryValidationError("Search query must be a string.")

        clean_query = query.strip()
        if not clean_query:
            raise QueryValidationError("Search query cannot be empty or contain only whitespace.")

        if len(clean_query) > 2000:
            raise QueryValidationError("Search query exceeds maximum length of 2000 characters.")

        if not isinstance(top_k, int) or top_k < 1:
            raise QueryValidationError(f"top_k must be an integer >= 1 (got {top_k}).")

        if top_k > 100:
            raise QueryValidationError(f"top_k cannot exceed maximum limit of 100 (got {top_k}).")

        if not isinstance(candidate_k, int) or candidate_k < 1:
            raise QueryValidationError(f"candidate_k must be an integer >= 1 (got {candidate_k}).")

        if candidate_k > 100:
            raise QueryValidationError(f"candidate_k cannot exceed maximum limit of 100 (got {candidate_k}).")

        return clean_query

    async def answer(
        self,
        query: str,
        *,
        top_k: Optional[int] = None,
        candidate_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        temperature: Optional[float] = None,
    ) -> AskResponse:
        """
        Execute full grounded question answering pipeline.
        
        1. Validate query and limits.
        2. Retrieve precision reranked candidates.
        3. If no candidates found, short-circuit refusal without calling LLM.
        4. Assemble evidence blocks within token budget.
        5. Build prompt with injection resistance and grounding contract.
        6. Query LLM provider.
        7. Format AskResponse with timing and source metadata.
        """
        effective_top_k = top_k if top_k is not None else self._default_top_k
        requested_candidate_k = candidate_k if candidate_k is not None else self._default_candidate_k

        clean_query = self._validate_inputs(
            query=query,
            top_k=effective_top_k,
            candidate_k=requested_candidate_k,
        )

        effective_candidate_k = min(max(requested_candidate_k, effective_top_k), 100)
        total_start = time.perf_counter()

        # Step 1: Execute two-stage precision retrieval (Hybrid + Reranking)
        retrieval_start = time.perf_counter()
        reranked_resp = await self._retriever.search(
            query=clean_query,
            top_k=effective_top_k,
            candidate_k=effective_candidate_k,
            document_id=document_id,
        )
        retrieval_latency_ms = round((time.perf_counter() - retrieval_start) * 1000, 2)

        # Step 2: Empty retrieval short-circuit refusal (Section 30)
        if not reranked_resp.results:
            total_latency_ms = round((time.perf_counter() - total_start) * 1000, 2)
            metrics.refusals_total.inc()
            log_event(
                logger=logger,
                event_name=EventName.GENERATION_COMPLETED,
                message=f"Zero retrieval candidates for query '{clean_query[:50]}'. Returning refusal without LLM call.",
                level=20,  # INFO
                extra={
                    "query": clean_query,
                    "document_id": str(document_id) if document_id else None,
                    "evidence_sufficient": False,
                    "refusal": True,
                    "total_latency_ms": total_latency_ms,
                },
            )
            return AskResponse(
                query=clean_query,
                answer=DEFAULT_REFUSAL_RESPONSE,
                evidence_sufficient=False,
                sources=[],
                provider=self._llm_provider.provider_name,
                model=self._llm_provider.model_name,
                latency_ms=total_latency_ms,
                retrieval_latency_ms=retrieval_latency_ms,
                context_assembly_latency_ms=0.0,
                generation_latency_ms=0.0,
                token_usage=None,
            )

        # Step 3: Context Assembly & Token Budgeting
        ctx_start = time.perf_counter()
        assembled = self._context_assembler.assemble(
            candidates=reranked_resp.results,
            max_chunks=effective_top_k,
        )
        context_assembly_latency_ms = round((time.perf_counter() - ctx_start) * 1000, 2)

        # Step 4: Prompt Construction
        system_prompt = GROUNDING_SYSTEM_PROMPT
        user_prompt = build_user_prompt(
            query=clean_query,
            formatted_context=assembled.formatted_text,
        )

        # Step 5: LLM Generation
        gen_start = time.perf_counter()
        gen_result = await self._llm_provider.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
        )
        generation_latency_ms = round((time.perf_counter() - gen_start) * 1000, 2)
        total_latency_ms = round((time.perf_counter() - total_start) * 1000, 2)

        # Step 6: Refusal Detection
        evidence_sufficient = not is_refusal_response(gen_result.text)

        # Step 7: Record metrics & Telemetry
        metrics.context_assembly_duration_seconds.observe(context_assembly_latency_ms / 1000.0)
        metrics.context_chunks.observe(float(len(assembled.sources)))
        metrics.generation_duration_seconds.observe(
            generation_latency_ms / 1000.0,
            labels={"provider": gen_result.provider, "model": gen_result.model},
        )
        metrics.generation_requests_total.inc(
            labels={"provider": gen_result.provider, "model": gen_result.model, "status": "success"}
        )
        if not evidence_sufficient:
            metrics.refusals_total.inc()

        if gen_result.usage is not None:
            metrics.generation_tokens_total.inc(
                amount=float(gen_result.usage.prompt_tokens),
                labels={"provider": gen_result.provider, "model": gen_result.model, "token_type": "prompt"},
            )
            metrics.generation_tokens_total.inc(
                amount=float(gen_result.usage.completion_tokens),
                labels={"provider": gen_result.provider, "model": gen_result.model, "token_type": "completion"},
            )
            metrics.generation_tokens_total.inc(
                amount=float(gen_result.usage.total_tokens),
                labels={"provider": gen_result.provider, "model": gen_result.model, "token_type": "total"},
            )

        log_event(
            logger=logger,
            event_name=EventName.GENERATION_COMPLETED,
            message=(
                f"RAG generation completed: query='{clean_query[:50]}' "
                f"sources={len(assembled.sources)} evidence_sufficient={evidence_sufficient} "
                f"retrieval_ms={retrieval_latency_ms} ctx_ms={context_assembly_latency_ms} "
                f"gen_ms={generation_latency_ms} total_ms={total_latency_ms}"
            ),
            extra={
                "query": clean_query,
                "provider": gen_result.provider,
                "model": gen_result.model,
                "sources_count": len(assembled.sources),
                "evidence_sufficient": evidence_sufficient,
                "retrieval_latency_ms": retrieval_latency_ms,
                "context_assembly_latency_ms": context_assembly_latency_ms,
                "generation_latency_ms": generation_latency_ms,
                "total_latency_ms": total_latency_ms,
            },
        )

        token_usage_obj = None
        if gen_result.usage is not None:
            token_usage_obj = TokenUsage(
                prompt_tokens=gen_result.usage.prompt_tokens,
                completion_tokens=gen_result.usage.completion_tokens,
                total_tokens=gen_result.usage.total_tokens,
            )

        return AskResponse(
            query=clean_query,
            answer=gen_result.text,
            evidence_sufficient=evidence_sufficient,
            sources=assembled.sources,
            provider=gen_result.provider,
            model=gen_result.model,
            latency_ms=total_latency_ms,
            retrieval_latency_ms=retrieval_latency_ms,
            context_assembly_latency_ms=context_assembly_latency_ms,
            generation_latency_ms=generation_latency_ms,
            token_usage=token_usage_obj,
        )

