"""Mock reranker provider for fast, deterministic unit testing without model weights."""

from typing import Callable, Dict, List, Optional
import uuid
from app.core.errors import QueryValidationError
from app.schemas.retrieval import HybridSearchResult, RerankedSearchResult
from app.services.reranking.base import BaseReranker


class MockReranker(BaseReranker):
    """
    Mock reranker for tests.
    
    Can be configured with fixed scores mapped by chunk_id,
    or a scoring callback function, or default deterministic scores.
    """

    def __init__(
        self,
        model_name: str = "mock-cross-encoder",
        score_map: Optional[Dict[uuid.UUID, float]] = None,
        scoring_fn: Optional[Callable[[str, str], float]] = None,
    ):
        self._model_name = model_name
        self._score_map = score_map or {}
        self._scoring_fn = scoring_fn

    @property
    def model_name(self) -> str:
        return self._model_name

    def set_score_map(self, score_map: Dict[uuid.UUID, float]) -> None:
        """Update explicit score mapping for test scenarios."""
        self._score_map = score_map

    async def rerank(
        self,
        query: str,
        candidates: List[HybridSearchResult],
        *,
        top_k: Optional[int] = None,
    ) -> List[RerankedSearchResult]:
        """Rerank candidates using configured mock scores or deterministic ranking."""
        if not isinstance(query, str) or not query.strip():
            raise QueryValidationError("Search query cannot be empty or contain only whitespace.")

        if not candidates:
            return []

        scored_items = []
        for idx, cand in enumerate(candidates):
            if cand.chunk_id in self._score_map:
                rerank_score = self._score_map[cand.chunk_id]
            elif self._scoring_fn is not None:
                rerank_score = self._scoring_fn(query, cand.content)
            else:
                # Default mock score: descending based on index with offset
                rerank_score = round(10.0 - (idx * 0.5), 4)

            scored_items.append((cand, rerank_score))

        # Deterministic sorting:
        # 1. rerank_score DESC
        # 2. rrf_score DESC
        # 3. str(chunk_id) ASC
        def sort_key(item):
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

