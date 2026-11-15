"""Hybrid retrieval service combining vector and lexical search via Reciprocal Rank Fusion (RRF)."""

import time
import uuid
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.errors import QueryValidationError
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics
from app.schemas.retrieval import HybridSearchResponse, HybridSearchResult
from app.services.retrieval.base import BaseRetriever
from app.services.retrieval.lexical import LexicalRetriever
from app.services.retrieval.vector import VectorRetriever

logger = get_logger(__name__)


class HybridRetriever(BaseRetriever[HybridSearchResult]):
    """
    Production hybrid retrieval coordinator.
    
    Combines dense semantic vector retrieval (pgvector) and sparse lexical retrieval
    (PostgreSQL full-text search) using Reciprocal Rank Fusion (RRF).
    
    RRF(d) = SUM_{m in {vector, lexical}} ( 1 / (RRF_K + rank_m(d)) )
    where rank_m(d) is the 1-based rank position in retrieval system m.
    """

    def __init__(
        self,
        db: AsyncSession,
        vector_retriever: Optional[VectorRetriever] = None,
        lexical_retriever: Optional[LexicalRetriever] = None,
        default_top_k: Optional[int] = None,
        default_candidate_k: Optional[int] = None,
        default_rrf_k: Optional[int] = None,
    ):
        self._db = db
        settings = get_settings()
        self._vector_retriever = vector_retriever or VectorRetriever(db=db)
        self._lexical_retriever = lexical_retriever or LexicalRetriever(db=db)
        self._default_top_k = default_top_k or settings.RETRIEVAL_TOP_K
        self._default_candidate_k = default_candidate_k or settings.HYBRID_CANDIDATE_K
        self._default_rrf_k = default_rrf_k or settings.RRF_K

    def _validate_inputs(
        self,
        query: str,
        top_k: int,
        candidate_k: int,
        rrf_k: int,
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

        if not isinstance(rrf_k, int) or rrf_k < 1:
            raise QueryValidationError(f"rrf_k must be an integer >= 1 (got {rrf_k}).")

        return clean_query

    async def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        candidate_k: Optional[int] = None,
        rrf_k: Optional[int] = None,
        **kwargs: Any,
    ) -> List[HybridSearchResult]:
        """
        Execute hybrid retrieval and return top-k ranked HybridSearchResult objects.
        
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
    ) -> HybridSearchResponse:
        """
        Execute hybrid retrieval pipeline:
        1. Query dense vector retriever for top candidate_k chunks.
        2. Query sparse lexical retriever for top candidate_k chunks.
        3. Merge candidate sets using Reciprocal Rank Fusion (RRF).
        4. Apply deterministic tie-breaking.
        5. Return top_k candidates with execution telemetry and provenance.
        """
        effective_top_k = top_k if top_k is not None else self._default_top_k
        requested_candidate_k = candidate_k if candidate_k is not None else self._default_candidate_k
        effective_rrf_k = rrf_k if rrf_k is not None else self._default_rrf_k

        clean_query = self._validate_inputs(
            query=query,
            top_k=effective_top_k,
            candidate_k=requested_candidate_k,
            rrf_k=effective_rrf_k,
        )

        # Candidate pool must always be at least the requested final top_k
        effective_candidate_k = min(max(requested_candidate_k, effective_top_k), 100)

        total_start = time.perf_counter()

        # 1. Execute vector retrieval
        # Note: Sequential execution on the shared SQLAlchemy AsyncSession preserves
        # thread safety and prevents session concurrency collisions.
        v_start = time.perf_counter()
        vector_resp = await self._vector_retriever.search(
            query=clean_query,
            top_k=effective_candidate_k,
            document_id=document_id,
        )
        vector_latency_ms = round((time.perf_counter() - v_start) * 1000, 2)

        # 2. Execute lexical retrieval
        l_start = time.perf_counter()
        lexical_resp = await self._lexical_retriever.search(
            query=clean_query,
            top_k=effective_candidate_k,
            document_id=document_id,
        )
        lexical_latency_ms = round((time.perf_counter() - l_start) * 1000, 2)

        # 3. Reciprocal Rank Fusion (RRF)
        fusion_start = time.perf_counter()
        candidates: Dict[uuid.UUID, Dict[str, Any]] = {}

        # 3a. Process Vector Candidates (1-based ranks)
        for rank_idx, chunk in enumerate(vector_resp.results, start=1):
            contribution = 1.0 / (effective_rrf_k + rank_idx)
            candidates[chunk.chunk_id] = {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "document_filename": chunk.document_filename,
                "content": chunk.content,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "token_count": chunk.token_count,
                "metadata": dict(chunk.metadata or {}),
                "rrf_score": contribution,
                "vector_rank": rank_idx,
                "vector_score": chunk.score,
                "lexical_rank": None,
                "lexical_score": None,
                "sources": ["vector"],
            }

        # 3b. Process Lexical Candidates (1-based ranks)
        for rank_idx, chunk in enumerate(lexical_resp.results, start=1):
            contribution = 1.0 / (effective_rrf_k + rank_idx)
            if chunk.chunk_id in candidates:
                cand = candidates[chunk.chunk_id]
                cand["rrf_score"] += contribution
                cand["lexical_rank"] = rank_idx
                cand["lexical_score"] = chunk.score
                if "lexical" not in cand["sources"]:
                    cand["sources"].append("lexical")
            else:
                candidates[chunk.chunk_id] = {
                    "chunk_id": chunk.chunk_id,
                    "document_id": chunk.document_id,
                    "document_filename": chunk.document_filename,
                    "content": chunk.content,
                    "page_number": chunk.page_number,
                    "chunk_index": chunk.chunk_index,
                    "token_count": chunk.token_count,
                    "metadata": dict(chunk.metadata or {}),
                    "rrf_score": contribution,
                    "vector_rank": None,
                    "vector_score": None,
                    "lexical_rank": rank_idx,
                    "lexical_score": chunk.score,
                    "sources": ["lexical"],
                }

        # 4. Deterministic Tie-Breaking & Sorting
        # Ordering hierarchy:
        # 1. rrf_score DESC
        # 2. best source rank ASC (e.g. rank 1 precedes rank 2)
        # 3. chunk_id ASC (string/UUID comparison)
        def rrf_sort_key(item: Dict[str, Any]) -> Tuple[float, int, str]:
            best_rank = min(
                item["vector_rank"] if item["vector_rank"] is not None else 999999,
                item["lexical_rank"] if item["lexical_rank"] is not None else 999999,
            )
            return (-item["rrf_score"], best_rank, str(item["chunk_id"]))

        sorted_candidates = sorted(candidates.values(), key=rrf_sort_key)
        top_candidates = sorted_candidates[:effective_top_k]

        final_results: List[HybridSearchResult] = []
        for item in top_candidates:
            final_results.append(
                HybridSearchResult(
                    chunk_id=item["chunk_id"],
                    document_id=item["document_id"],
                    document_filename=item["document_filename"],
                    content=item["content"],
                    page_number=item["page_number"],
                    chunk_index=item["chunk_index"],
                    token_count=item["token_count"],
                    score=round(item["rrf_score"], 6),
                    rrf_score=round(item["rrf_score"], 6),
                    vector_rank=item["vector_rank"],
                    lexical_rank=item["lexical_rank"],
                    vector_score=item["vector_score"],
                    lexical_score=item["lexical_score"],
                    sources=item["sources"],
                    metadata=item["metadata"],
                )
            )

        fusion_latency_ms = round((time.perf_counter() - fusion_start) * 1000, 2)
        total_latency_ms = round((time.perf_counter() - total_start) * 1000, 2)

        # Record telemetry metrics
        metrics.retrieval_requests_total.inc(labels={"strategy": "hybrid"})
        metrics.retrieval_duration_seconds.observe(total_latency_ms / 1000.0, labels={"strategy": "hybrid"})
        metrics.retrieval_results_total.inc(amount=float(len(final_results)), labels={"strategy": "hybrid"})
        if len(final_results) == 0:
            metrics.retrieval_zero_results_total.inc(labels={"strategy": "hybrid"})

        log_event(
            logger=logger,
            event_name=EventName.RETRIEVAL_COMPLETED,
            message=(
                f"Hybrid search executed: query='{clean_query[:50]}' "
                f"vector_candidates={len(vector_resp.results)} "
                f"lexical_candidates={len(lexical_resp.results)} "
                f"fused_results={len(final_results)}/{effective_top_k} "
                f"total_ms={total_latency_ms}"
            ),
            extra={
                "strategy": "hybrid",
                "query": clean_query,
                "top_k": effective_top_k,
                "candidate_k": effective_candidate_k,
                "rrf_k": effective_rrf_k,
                "document_id": str(document_id) if document_id else None,
                "vector_count": len(vector_resp.results),
                "lexical_count": len(lexical_resp.results),
                "fused_count": len(final_results),
                "total_latency_ms": total_latency_ms,
            },
        )

        return HybridSearchResponse(
            query=clean_query,
            total_results=len(final_results),
            results=final_results,
            latency_ms=total_latency_ms,
            vector_latency_ms=vector_latency_ms,
            lexical_latency_ms=lexical_latency_ms,
            fusion_latency_ms=fusion_latency_ms,
        )
