"""Abstract base interface for retrieval strategies."""

from abc import ABC, abstractmethod
from typing import Any, Generic, List, Optional, TypeVar
import uuid

SearchResultT = TypeVar("SearchResultT")


class BaseRetriever(ABC, Generic[SearchResultT]):
    """Abstract interface defining the retrieval contract for RAG pipelines."""

    @abstractmethod
    async def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        document_id: Optional[uuid.UUID] = None,
        **kwargs: Any,
    ) -> List[SearchResultT]:
        """
        Retrieve candidate chunks ranked by relevance to the query.
        
        Args:
            query: Search query string.
            top_k: Maximum candidate count to return.
            document_id: Optional UUID scoping retrieval to a specific document.
            **kwargs: Strategy-specific parameters (e.g. min_similarity or min_score).
            
        Returns:
            List of ranked candidate objects.
        """
        pass
