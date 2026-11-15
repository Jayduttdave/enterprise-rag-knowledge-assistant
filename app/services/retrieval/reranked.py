"""Orchestration service combining hybrid retrieval and cross-encoder reranking."""

import time
from typing import Any, List, Optional
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.errors import QueryValidationError
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics
from app.schemas.retrieval import RerankedSearchResponse, RerankedSearchResult
from app.services.reranking.base import BaseReranker
from app.services.reranking.factory import get_reranker
from app.services.retrieval.base import BaseRetriever
from app.services.retrieval.hybrid import HybridRetriever

logger = get_logger(__name__)


class RerankedRetriever(BaseRetriever[RerankedSearchResult]):
    """
    Two-stage production retrieval pipeline:
    Stage 1 (Recall): Hybrid retrieval combining dense vector and sparse lexical search via RRF.
    Stage 2 (Precision): Cross-encoder joint (query, chunk) reranking over the hybrid candidate pool.
    """

    def __init__(
        self,
        db: AsyncSession,
        hybrid_retriever: Optional[HybridRetriever] = None,
        reranker: Optional[BaseReranker] = None,
        default_top_k: Optional[int] = None,
        default_candidate_k: Optional[int] = None,
    ):
        self._db = db
        settings = get_settings()
        self._hybrid_retriever = hybrid_retriever or HybridRetriever(db=db)
        self._reranker = reranker or get_reranker()
        self._default_top_k = default_top_k or settings.RERANKER_TOP_K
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

    async def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        candidate_k: Optional[int] = None,
        rrf_k: Optional[int] = None,
        **kwargs: Any,
    ) -> List[RerankedSearchResult]:
        """
        Execute reranked retrieval pipeline and return top-k ranked RerankedSearchResult objects.
        
        Satisfies BaseRetriever interface.
        """
        response = await self.search(
            query=query,
            top_k=top_k,
            document_id=document_id,
            candidate_k=candidate_k,
            rrf_k=rrf_k,
        )
        return response.results

    async def search(
        self,
        query: str,
        *,
        top_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        candidate_k: Optional[int] = None,
        rrf_k: Optional[int] = None,
    ) -> RerankedSearchResponse:
        """
        Execute two-stage retrieval and reranking:
        1. Fetch top candidate_k chunks via HybridRetriever (Dense + Sparse + RRF).
        2. Score (query, candidate.content) pairs jointly with Cross-Encoder.
        3. Sort deterministically: (rerank_score DESC, rrf_score DESC, str(chunk_id) ASC).
        4. Truncate to top_k and return with telemetry.
        """
        effective_top_k = top_k if top_k is not None else self._default_top_k
        requested_candidate_k = candidate_k if candidate_k is not None else self._default_candidate_k

        clean_query = self._validate_inputs(
            query=query,
            top_k=effective_top_k,
            candidate_k=requested_candidate_k,
        )

        # Candidate pool must always be at least the requested final top_k
        effective_candidate_k = min(max(requested_candidate_k, effective_top_k), 100)

        total_start = time.perf_counter()

        # Stage 1: Hybrid Candidate Retrieval (Recall)
        h_start = time.perf_counter()
        hybrid_resp = await self._hybrid_retriever.search(
            query=clean_query,
            top_k=effective_candidate_k,
            candidate_k=effective_candidate_k,
            document_id=document_id,
            rrf_k=rrf_k,
        )
        hybrid_latency_ms = round((time.perf_counter() - h_start) * 1000, 2)

        # If hybrid search yielded zero candidates, return immediately
        if not hybrid_resp.results:
            total_latency_ms = round((time.perf_counter() - total_start) * 1000, 2)
            metrics.retrieval_requests_total.inc(labels={"strategy": "reranked"})
            metrics.retrieval_duration_seconds.observe(total_latency_ms / 1000.0, labels={"strategy": "reranked"})
            metrics.retrieval_zero_results_total.inc(labels={"strategy": "reranked"})
            log_event(
                logger=logger,
                event_name=EventName.RERANKING_COMPLETED,
                message=f"Reranked search zero candidates for query '{clean_query[:50]}'",
                extra={
                    "strategy": "reranked",
                    "query": clean_query,
                    "top_k": effective_top_k,
                    "candidate_k": effective_candidate_k,
                    "results_count": 0,
                    "total_latency_ms": total_latency_ms,
                },
            )
            return RerankedSearchResponse(
                query=clean_query,
                total_results=0,
                results=[],
                latency_ms=total_latency_ms,
                hybrid_latency_ms=hybrid_latency_ms,
                reranker_latency_ms=0.0,
                candidate_count=0,
            )

        # Stage 2: Cross-Encoder Precision Reranking
        r_start = time.perf_counter()
        reranked_results = await self._reranker.rerank(
            query=clean_query,
            candidates=hybrid_resp.results,
            top_k=effective_top_k,
        )
        reranker_latency_ms = round((time.perf_counter() - r_start) * 1000, 2)
        total_latency_ms = round((time.perf_counter() - total_start) * 1000, 2)

        # Record telemetry metrics
        metrics.retrieval_requests_total.inc(labels={"strategy": "reranked"})
        metrics.retrieval_duration_seconds.observe(total_latency_ms / 1000.0, labels={"strategy": "reranked"})
        metrics.reranking_duration_seconds.observe(reranker_latency_ms / 1000.0)
        metrics.retrieval_results_total.inc(amount=float(len(reranked_results)), labels={"strategy": "reranked"})
        if len(reranked_results) == 0:
            metrics.retrieval_zero_results_total.inc(labels={"strategy": "reranked"})

        log_event(
            logger=logger,
            event_name=EventName.RERANKING_COMPLETED,
            message=(
                f"Reranked search executed: query='{clean_query[:50]}' "
                f"candidates={len(hybrid_resp.results)} reranked={len(reranked_results)}/{effective_top_k} "
                f"hybrid_ms={hybrid_latency_ms} reranker_ms={reranker_latency_ms} total_ms={total_latency_ms}"
            ),
            extra={
                "strategy": "reranked",
                "query": clean_query,
                "top_k": effective_top_k,
                "candidate_k": effective_candidate_k,
                "document_id": str(document_id) if document_id else None,
                "candidate_count": len(hybrid_resp.results),
                "final_count": len(reranked_results),
                "hybrid_latency_ms": hybrid_latency_ms,
                "reranker_latency_ms": reranker_latency_ms,
                "total_latency_ms": total_latency_ms,
                "model_name": self._reranker.model_name,
            },
        )

        return RerankedSearchResponse(
            query=clean_query,
            total_results=len(reranked_results),
            results=reranked_results,
            latency_ms=total_latency_ms,
            hybrid_latency_ms=hybrid_latency_ms,
            reranker_latency_ms=reranker_latency_ms,
            candidate_count=len(hybrid_resp.results),
        )

