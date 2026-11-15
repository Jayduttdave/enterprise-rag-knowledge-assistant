"""Sparse lexical retrieval service using PostgreSQL full-text search and GIN indexing."""

import re
import time
import uuid
from typing import Any, Dict, List, Optional, Set
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.errors import QueryValidationError
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document
from app.schemas.retrieval import LexicalSearchResponse, LexicalSearchResult
from app.services.retrieval.base import BaseRetriever

logger = get_logger(__name__)

# Standard English stop words utilized for fallback query inspection
ENGLISH_STOP_WORDS: Set[str] = {
    "a", "an", "the", "in", "on", "at", "to", "for", "of", "with", "by", "from",
    "up", "about", "into", "over", "after", "is", "are", "was", "were", "be",
    "been", "being", "have", "has", "had", "do", "does", "did", "and", "but",
    "if", "or", "because", "as", "until", "while", "that", "this", "these", "those",
    "then", "so", "than", "too", "very", "can", "will", "just", "should", "now",
}


class LexicalRetriever(BaseRetriever[LexicalSearchResult]):
    """
    Production sparse lexical retrieval service.
    
    Coordinates PostgreSQL native full-text search using tsvector columns,
    websearch_to_tsquery query transformation, GIN index utilization,
    ts_rank_cd cover density scoring, and document-level filtering.
    """

    def __init__(
        self,
        db: AsyncSession,
        default_top_k: Optional[int] = None,
        text_config: str = "english",
    ):
        self._db = db
        settings = get_settings()
        self._default_top_k = default_top_k or settings.RETRIEVAL_TOP_K
        self._text_config = text_config

    def _validate_inputs(
        self,
        query: str,
        top_k: int,
        min_score: Optional[float],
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

        if min_score is not None:
            if not isinstance(min_score, (int, float)) or min_score < 0.0:
                raise QueryValidationError(
                    f"min_score must be a non-negative float >= 0.0 (got {min_score})."
                )

        return clean_query

    async def _execute_postgres_query(
        self,
        clean_query: str,
        top_k: int,
        document_id: Optional[uuid.UUID],
        min_score: Optional[float],
    ) -> List[LexicalSearchResult]:
        """
        Execute native PostgreSQL full-text search query using GIN index.
        
        Uses websearch_to_tsquery for safe syntax parsing (unquoted terms,
        quotes for phrase match, minus for exclusion) and ts_rank_cd for
        cover density relevance ranking.
        """
        # Transform user query safely to tsquery expression
        ts_query = func.websearch_to_tsquery(self._text_config, clean_query)

        # Match expression: tsv_content @@ websearch_to_tsquery('english', query)
        match_expr = DocumentChunk.tsv_content.op("@@")(ts_query)

        # Cover-density ranking expression
        rank_expr = func.ts_rank_cd(DocumentChunk.tsv_content, ts_query).label("rank_score")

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
                rank_expr,
            )
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(match_expr)
        )

        if document_id is not None:
            stmt = stmt.where(DocumentChunk.document_id == document_id)

        if min_score is not None:
            stmt = stmt.where(func.ts_rank_cd(DocumentChunk.tsv_content, ts_query) >= min_score)

        # Order by cover-density score descending (most relevant first)
        stmt = stmt.order_by(rank_expr.desc()).limit(top_k)

        result = await self._db.execute(stmt)
        rows = result.all()

        results: List[LexicalSearchResult] = []
        for row in rows:
            results.append(
                LexicalSearchResult(
                    chunk_id=row.chunk_id,
                    document_id=row.document_id,
                    document_filename=row.document_filename,
                    content=row.content,
                    page_number=row.page_number,
                    chunk_index=row.chunk_index,
                    token_count=row.token_count or 0,
                    score=round(float(row.rank_score), 6),
                    metadata=dict(row.chunk_metadata or {}),
                )
            )

        return results

    async def _execute_sqlite_fallback(
        self,
        clean_query: str,
        top_k: int,
        document_id: Optional[uuid.UUID],
        min_score: Optional[float],
    ) -> List[LexicalSearchResult]:
        """
        Dual-dialect fallback for SQLite test fixtures.
        
        Performs exact phrase and token matching with frequency and cover-density
        scoring in Python to preserve deterministic ranking across test suites.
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
            )
            .join(Document, DocumentChunk.document_id == Document.id)
        )

        if document_id is not None:
            stmt = stmt.where(DocumentChunk.document_id == document_id)

        result = await self._db.execute(stmt)
        rows = result.all()

        if not rows:
            return []

        # Parse quoted phrases and standalone tokens
        phrases = [p.strip().lower() for p in re.findall(r'"([^"]+)"', clean_query) if p.strip()]
        unquoted = re.sub(r'"[^"]+"', " ", clean_query)
        raw_tokens = [t.lower() for t in re.findall(r"[\w\-\.]+", unquoted)]

        # Separate stop words from content tokens
        content_tokens = [t for t in raw_tokens if t not in ENGLISH_STOP_WORDS]

        # If query consists solely of stop words with no phrases, full-text search returns 0 matches
        if not phrases and not content_tokens:
            return []

        search_tokens = content_tokens if content_tokens else raw_tokens
        all_query_terms = phrases + search_tokens
        total_query_terms = len(all_query_terms)

        candidates = []
        for row in rows:
            text = row.content or ""
            text_lower = text.lower()

            matched_terms = 0
            total_occurrences = 0

            # 1. Check exact phrase matches
            phrase_hits = 0
            for phrase in phrases:
                count = text_lower.count(phrase)
                if count > 0:
                    phrase_hits += count
                    matched_terms += 1
                    total_occurrences += count

            # 2. Check token matches
            for token in search_tokens:
                pattern = r"(?<!\w)" + re.escape(token) + r"(?!\w)"
                matches = len(re.findall(pattern, text_lower))
                if matches > 0:
                    matched_terms += 1
                    total_occurrences += matches

            # Chunks with zero term matches are excluded
            if matched_terms == 0:
                continue

            # Calculate cover-density and frequency score
            term_coverage = matched_terms / max(1, total_query_terms)
            words = text.split()
            word_count = max(1, len(words))
            density_factor = min(0.5, (total_occurrences / word_count) * 4.0)
            phrase_bonus = min(0.3, phrase_hits * 0.15)

            # Combined score in range [0.0, 1.5]
            lexical_score = round(term_coverage * 0.6 + density_factor + phrase_bonus, 4)

            if min_score is not None and lexical_score < min_score:
                continue

            candidates.append(
                LexicalSearchResult(
                    chunk_id=row.chunk_id,
                    document_id=row.document_id,
                    document_filename=row.document_filename,
                    content=row.content,
                    page_number=row.page_number,
                    chunk_index=row.chunk_index,
                    token_count=row.token_count or 0,
                    score=lexical_score,
                    metadata=dict(row.chunk_metadata or {}),
                )
            )

        # Sort descending by score (highest lexical relevance first)
        candidates.sort(key=lambda x: x.score, reverse=True)
        return candidates[:top_k]

    async def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        min_score: Optional[float] = None,
        **kwargs: Any,
    ) -> List[LexicalSearchResult]:
        """
        Execute lexical retrieval and return ranked list of LexicalSearchResult objects.
        
        Satisfies BaseRetriever interface.
        """
        response = await self.search(
            query=query,
            top_k=top_k,
            document_id=document_id,
            min_score=min_score,
        )
        return response.results

    async def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        min_score: Optional[float] = None,
    ) -> LexicalSearchResponse:
        """
        Execute full sparse lexical search pipeline with timing telemetry.
        
        Returns LexicalSearchResponse with candidate chunks and execution latency.
        """
        effective_top_k = top_k if top_k is not None else self._default_top_k
        clean_query = self._validate_inputs(query, effective_top_k, min_score)

        total_start = time.perf_counter()

        bind = self._db.get_bind()
        dialect_name = bind.dialect.name if bind is not None else "postgresql"

        db_start = time.perf_counter()
        if dialect_name == "postgresql":
            results = await self._execute_postgres_query(
                clean_query=clean_query,
                top_k=effective_top_k,
                document_id=document_id,
                min_score=min_score,
            )
        else:
            results = await self._execute_sqlite_fallback(
                clean_query=clean_query,
                top_k=effective_top_k,
                document_id=document_id,
                min_score=min_score,
            )

        db_latency_ms = round((time.perf_counter() - db_start) * 1000, 2)
        total_latency_ms = round((time.perf_counter() - total_start) * 1000, 2)

        # Record telemetry metrics
        metrics.retrieval_requests_total.inc(labels={"strategy": "lexical"})
        metrics.retrieval_duration_seconds.observe(total_latency_ms / 1000.0, labels={"strategy": "lexical"})
        metrics.retrieval_results_total.inc(amount=float(len(results)), labels={"strategy": "lexical"})
        if len(results) == 0:
            metrics.retrieval_zero_results_total.inc(labels={"strategy": "lexical"})

        log_event(
            logger=logger,
            event_name=EventName.RETRIEVAL_COMPLETED,
            message=(
                f"Lexical search executed: query='{clean_query[:50]}' "
                f"results={len(results)}/{effective_top_k} "
                f"db_ms={db_latency_ms} total_ms={total_latency_ms}"
            ),
            extra={
                "strategy": "lexical",
                "query": clean_query,
                "top_k": effective_top_k,
                "document_id": str(document_id) if document_id else None,
                "results_count": len(results),
                "total_latency_ms": total_latency_ms,
            },
        )

        return LexicalSearchResponse(
            query=clean_query,
            total_results=len(results),
            results=results,
            latency_ms=total_latency_ms,
            database_latency_ms=db_latency_ms,
        )
