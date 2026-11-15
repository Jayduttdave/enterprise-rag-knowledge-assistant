"""Semantic vector retrieval service using PostgreSQL + pgvector and HNSW indexing."""

import time
import uuid
from typing import Any, Dict, List, Optional
import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.errors import EmbeddingError, QueryValidationError
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document
from app.schemas.retrieval import VectorSearchResponse, VectorSearchResult
from app.services.embeddings.base import BaseEmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider
from app.services.retrieval.base import BaseRetriever

logger = get_logger(__name__)


class VectorRetriever(BaseRetriever):
    """
    Production semantic vector retrieval service.
    
    Coordinates query embedding generation, pgvector cosine distance calculation,
    HNSW index utilization, document-level filtering, similarity thresholding,
    and structured candidate ranking.
    """

    def __init__(
        self,
        db: AsyncSession,
        embedding_provider: Optional[BaseEmbeddingProvider] = None,
        default_top_k: Optional[int] = None,
        default_min_similarity: Optional[float] = None,
    ):
        self._db = db
        settings = get_settings()
        self._provider = embedding_provider or get_embedding_provider()
        self._default_top_k = default_top_k or settings.RETRIEVAL_TOP_K
        self._default_min_similarity = (
            default_min_similarity
            if default_min_similarity is not None
            else settings.RETRIEVAL_MIN_SIMILARITY
        )

    def _validate_inputs(
        self,
        query: str,
        top_k: int,
        min_similarity: Optional[float],
    ) -> str:
        """Validate search parameters and return clean query string."""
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

        if min_similarity is not None:
            if not isinstance(min_similarity, (int, float)) or min_similarity < -1.0 or min_similarity > 1.0:
                raise QueryValidationError(
                    f"min_similarity must be a float between -1.0 and 1.0 (got {min_similarity})."
                )

        return clean_query

    async def _execute_postgres_query(
        self,
        query_vector: List[float],
        top_k: int,
        document_id: Optional[uuid.UUID],
        min_similarity: Optional[float],
    ) -> List[VectorSearchResult]:
        """
        Execute native pgvector cosine distance query using HNSW index.
        
        pgvector <=> operator computes cosine distance:
            distance = 1 - (u . v) / (||u|| * ||v||)
            score = 1.0 - distance
        """
        dist_expr = DocumentChunk.embedding.cosine_distance(query_vector)
        distance_col = dist_expr.label("distance")

        stmt = (
            select(
                DocumentChunk.id.label("chunk_id"),
                DocumentChunk.document_id.label("document_id"),
                Document.filename.label("document_filename"),
                DocumentChunk.content.label("content"),
                DocumentChunk.page_number.label("page_number"),
                DocumentChunk.chunk_index.label("chunk_index"),
                DocumentChunk.token_count.label("token_count"),
                DocumentChunk.chunk_metadata.label("chunk_metadata"),
                distance_col,
            )
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(DocumentChunk.embedding.is_not(None))
        )

        if document_id is not None:
            stmt = stmt.where(DocumentChunk.document_id == document_id)

        if min_similarity is not None:
            # score = 1.0 - distance >= min_similarity <=> distance <= (1.0 - min_similarity)
            max_distance = 1.0 - min_similarity
            stmt = stmt.where(dist_expr <= max_distance)

        # Ordering by exact cosine distance expression leverages the ix_chunks_embedding_hnsw index
        stmt = stmt.order_by(dist_expr.asc()).limit(top_k)

        result = await self._db.execute(stmt)
        rows = result.all()

        results: List[VectorSearchResult] = []
        for row in rows:
            dist = float(row.distance)
            sim_score = round(1.0 - dist, 6)
            results.append(
                VectorSearchResult(
                    chunk_id=row.chunk_id,
                    document_id=row.document_id,
                    document_filename=row.document_filename,
                    content=row.content,
                    page_number=row.page_number,
                    chunk_index=row.chunk_index,
                    token_count=row.token_count or 0,
                    score=sim_score,
                    distance=round(dist, 6),
                    metadata=dict(row.chunk_metadata or {}),
                )
            )

        return results

    async def _execute_sqlite_fallback(
        self,
        query_vector: List[float],
        top_k: int,
        document_id: Optional[uuid.UUID],
        min_similarity: Optional[float],
    ) -> List[VectorSearchResult]:
        """
        Dual-dialect fallback for SQLite test fixtures.
        
        Fetches chunk embeddings from SQLite and evaluates exact cosine similarity
        in Python using NumPy to preserve identical ranking semantics.
        """
        stmt = (
            select(
                DocumentChunk.id.label("chunk_id"),
                DocumentChunk.document_id.label("document_id"),
                Document.filename.label("document_filename"),
                DocumentChunk.content.label("content"),
                DocumentChunk.page_number.label("page_number"),
                DocumentChunk.chunk_index.label("chunk_index"),
                DocumentChunk.token_count.label("token_count"),
                DocumentChunk.chunk_metadata.label("chunk_metadata"),
                DocumentChunk.embedding.label("embedding"),
            )
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(DocumentChunk.embedding.is_not(None))
        )

        if document_id is not None:
            stmt = stmt.where(DocumentChunk.document_id == document_id)

        result = await self._db.execute(stmt)
        rows = result.all()

        if not rows:
            return []

        q_vec = np.array(query_vector, dtype=np.float32)
        q_norm = float(np.linalg.norm(q_vec))
        if q_norm == 0.0:
            q_norm = 1.0

        candidates = []
        for row in rows:
            emb_raw = row.embedding
            if not emb_raw:
                continue

            e_vec = np.array(emb_raw, dtype=np.float32)
            e_norm = float(np.linalg.norm(e_vec))
            if e_norm == 0.0:
                continue

            # Compute cosine similarity
            sim = float(np.dot(q_vec, e_vec) / (q_norm * e_norm))
            # Bound numeric drift to [-1.0, 1.0]
            sim = max(-1.0, min(1.0, sim))
            dist = float(1.0 - sim)

            if min_similarity is not None and sim < min_similarity:
                continue

            candidates.append(
                VectorSearchResult(
                    chunk_id=row.chunk_id,
                    document_id=row.document_id,
                    document_filename=row.document_filename,
                    content=row.content,
                    page_number=row.page_number,
                    chunk_index=row.chunk_index,
                    token_count=row.token_count or 0,
                    score=round(sim, 6),
                    distance=round(dist, 6),
                    metadata=dict(row.chunk_metadata or {}),
                )
            )

        # Sort by distance ASC (score DESC)
        candidates.sort(key=lambda x: x.distance)
        return candidates[:top_k]

    async def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        min_similarity: Optional[float] = None,
    ) -> List[VectorSearchResult]:
        """
        Execute vector retrieval and return ranked list of VectorSearchResult objects.
        
        Satisfies BaseRetriever interface.
        """
        response = await self.search(
            query=query,
            top_k=top_k,
            document_id=document_id,
            min_similarity=min_similarity,
        )
        return response.results

    async def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        min_similarity: Optional[float] = None,
    ) -> VectorSearchResponse:
        """
        Execute complete vector search pipeline with full telemetry and metadata.
        
        Returns VectorSearchResponse containing results, counts, and latency metrics.
        """
        effective_top_k = top_k if top_k is not None else self._default_top_k
        effective_min_sim = min_similarity if min_similarity is not None else self._default_min_similarity

        clean_query = self._validate_inputs(query, effective_top_k, effective_min_sim)

        total_start = time.perf_counter()

        # 1. Generate query embedding using active provider
        embed_start = time.perf_counter()
        query_vector = await self._provider.embed_query(clean_query)
        embed_latency_ms = round((time.perf_counter() - embed_start) * 1000, 2)

        # Validate query vector dimension
        if len(query_vector) != self._provider.dimension:
            raise EmbeddingError(
                f"Query vector dimension mismatch: expected {self._provider.dimension}, got {len(query_vector)}."
            )

        # 2. Execute similarity retrieval against database
        db_start = time.perf_counter()
        bind = self._db.get_bind()
        dialect_name = bind.dialect.name if bind is not None else "postgresql"

        if dialect_name == "postgresql":
            results = await self._execute_postgres_query(
                query_vector=query_vector,
                top_k=effective_top_k,
                document_id=document_id,
                min_similarity=effective_min_sim,
            )
        else:
            results = await self._execute_sqlite_fallback(
                query_vector=query_vector,
                top_k=effective_top_k,
                document_id=document_id,
                min_similarity=effective_min_sim,
            )

        db_latency_ms = round((time.perf_counter() - db_start) * 1000, 2)
        total_latency_ms = round((time.perf_counter() - total_start) * 1000, 2)

        # Record telemetry metrics
        metrics.retrieval_requests_total.inc(labels={"strategy": "vector"})
        metrics.retrieval_duration_seconds.observe(total_latency_ms / 1000.0, labels={"strategy": "vector"})
        metrics.retrieval_results_total.inc(amount=float(len(results)), labels={"strategy": "vector"})
        if len(results) == 0:
            metrics.retrieval_zero_results_total.inc(labels={"strategy": "vector"})

        log_event(
            logger=logger,
            event_name=EventName.RETRIEVAL_COMPLETED,
            message=(
                f"Vector search executed: query='{clean_query[:50]}' "
                f"results={len(results)}/{effective_top_k} "
                f"embed_ms={embed_latency_ms} db_ms={db_latency_ms} total_ms={total_latency_ms}"
            ),
            extra={
                "strategy": "vector",
                "query": clean_query,
                "top_k": effective_top_k,
                "document_id": str(document_id) if document_id else None,
                "results_count": len(results),
                "total_latency_ms": total_latency_ms,
            },
        )

        return VectorSearchResponse(
            query=clean_query,
            total_results=len(results),
            results=results,
            latency_ms=total_latency_ms,
            query_embedding_latency_ms=embed_latency_ms,
            database_latency_ms=db_latency_ms,
        )
