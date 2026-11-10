"""Abstract base class for cross-encoder rerankers."""

from abc import ABC, abstractmethod
from typing import List, Optional
from app.schemas.retrieval import HybridSearchResult, RerankedSearchResult


class BaseReranker(ABC):
    """Abstract interface defining the contract for cross-encoder rerankers."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the active cross-encoder model."""
        pass

    @abstractmethod
    async def rerank(
        self,
        query: str,
        candidates: List[HybridSearchResult],
        *,
        top_k: Optional[int] = None,
    ) -> List[RerankedSearchResult]:
        """
        Rerank a list of candidate chunks against a query.

        Args:
            query: The user search query string.
            candidates: List of candidate chunks retrieved from earlier retrieval stages.
            top_k: Maximum number of reranked candidates to return. If None, returns all candidates.

        Returns:
            List of RerankedSearchResult objects sorted by rerank_score descending.
        """
        pass

