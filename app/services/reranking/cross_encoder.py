"""Cross-Encoder local reranker implementation using sentence-transformers."""

import asyncio
from typing import Any, List, Optional, Tuple
import numpy as np
from app.core.errors import QueryValidationError, RerankingError
from app.core.logging import get_logger
from app.schemas.retrieval import HybridSearchResult, RerankedSearchResult
from app.services.reranking.base import BaseReranker

logger = get_logger(__name__)


class CrossEncoderReranker(BaseReranker):
    """
    Production Cross-Encoder reranker utilizing SentenceTransformers CrossEncoder.
    
    Evaluates (query, chunk_content) pairs jointly using full self-attention across
    the query and document tokens, producing fine-grained relevance logits.
    
    Runs batch predictions asynchronously in a worker thread to ensure the FastAPI
    event loop remains responsive.
    """

    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        batch_size: int = 16,
        max_length: int = 512,
        device: str = "cpu",
    ):
        self._model_name = model_name
        self._batch_size = batch_size
        self._max_length = max_length
        self._device = device
        self._model = None

        self._load_model()

    def _load_model(self) -> None:
        """Initialize and validate the CrossEncoder model instance."""
        try:
            from sentence_transformers import CrossEncoder

            logger.info(
                f"Loading CrossEncoder model '{self._model_name}' "
                f"[device={self._device}, max_length={self._max_length}, batch_size={self._batch_size}]..."
            )

            # Try loading cached/local weights first
            try:
                self._model = CrossEncoder(
                    self._model_name,
                    max_length=self._max_length,
                    device=self._device,
                    local_files_only=True,
                )
            except Exception:
                self._model = CrossEncoder(
                    self._model_name,
                    max_length=self._max_length,
                    device=self._device,
                )

            logger.info(
                f"CrossEncoder model '{self._model_name}' initialized successfully on device '{self._device}'"
            )

        except Exception as exc:
            if isinstance(exc, RerankingError):
                raise exc
            logger.exception(f"Failed to load CrossEncoder model '{self._model_name}': {exc}")
            raise RerankingError(
                f"Failed to initialize cross-encoder model '{self._model_name}': {str(exc)}",
                details={"model": self._model_name, "device": self._device},
            ) from exc

    @property
    def model_name(self) -> str:
        return self._model_name

    def _predict_sync(self, pairs: List[Tuple[str, str]], batch_size: int) -> List[float]:
        """Execute synchronous batch model inference within a worker thread."""
        if not pairs:
            return []

        try:
            raw_scores = self._model.predict(
                pairs,
                batch_size=batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
            )

            # Normalize output shape to List[float]
            if isinstance(raw_scores, np.ndarray):
                if raw_scores.ndim == 0:
                    return [float(raw_scores)]
                return [float(s) for s in raw_scores]
            elif isinstance(raw_scores, (int, float)):
                return [float(raw_scores)]
            else:
                return [float(s) for s in raw_scores]

        except Exception as exc:
            logger.exception(f"Error during CrossEncoder inference: {exc}")
            raise RerankingError(
                f"Cross-encoder inference failed: {str(exc)}",
                details={"model": self._model_name, "batch_size": batch_size, "pair_count": len(pairs)},
            ) from exc

    async def rerank(
        self,
        query: str,
        candidates: List[HybridSearchResult],
        *,
        top_k: Optional[int] = None,
    ) -> List[RerankedSearchResult]:
        """
        Rerank hybrid retrieval candidate chunks jointly with the search query.
        
        1. Validates inputs.
        2. Constructs (query, candidate.content) pairs.
        3. Executes batched inference in an async worker thread.
        4. Sorts deterministically: (rerank_score DESC, rrf_score DESC, str(chunk_id) ASC).
        5. Truncates to top_k and returns enriched RerankedSearchResult list.
        """
        if not isinstance(query, str):
            raise QueryValidationError("Search query must be a string.")

        clean_query = query.strip()
        if not clean_query:
            raise QueryValidationError("Search query cannot be empty or contain only whitespace.")

        if not candidates:
            return []

        # Construct pairs for cross-encoder inference
        pairs = [(clean_query, cand.content) for cand in candidates]

        # Execute batched inference in worker thread
        scores = await asyncio.to_thread(self._predict_sync, pairs, self._batch_size)

        if len(scores) != len(candidates):
            raise RerankingError(
                f"Mismatch between candidate count ({len(candidates)}) and score count ({len(scores)}).",
                details={"candidates": len(candidates), "scores": len(scores)},
            )

        scored_items: List[Tuple[HybridSearchResult, float]] = list(zip(candidates, scores))

        # Deterministic Sorting Hierarchy:
        # 1. rerank_score DESC (higher relevance logit first)
        # 2. rrf_score DESC (original hybrid rank fusion as secondary tie-breaker)
        # 3. str(chunk_id) ASC (lexicographical string for stable reproducible ties)
        def sort_key(item: Tuple[HybridSearchResult, float]) -> Tuple[float, float, str]:
            cand, score = item
            rrf = cand.rrf_score if cand.rrf_score is not None else 0.0
            return (-score, -rrf, str(cand.chunk_id))

        scored_items.sort(key=sort_key)

        effective_top_k = top_k if top_k is not None else len(scored_items)
        top_items = scored_items[:effective_top_k]

        results: List[RerankedSearchResult] = []
        for cand, score in top_items:
            results.append(
                RerankedSearchResult(
                    chunk_id=cand.chunk_id,
                    document_id=cand.document_id,
                    document_filename=cand.document_filename,
                    content=cand.content,
                    page_number=cand.page_number,
                    chunk_index=cand.chunk_index,
                    token_count=cand.token_count,
                    score=round(score, 6),
                    rerank_score=round(score, 6),
                    rrf_score=cand.rrf_score,
                    vector_rank=cand.vector_rank,
                    lexical_rank=cand.lexical_rank,
                    vector_score=cand.vector_score,
                    lexical_score=cand.lexical_score,
                    sources=cand.sources,
                    metadata=dict(cand.metadata or {}),
                )
            )

        return results

