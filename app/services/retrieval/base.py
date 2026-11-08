"""Abstract base interface for retrieval strategies."""

from abc import ABC, abstractmethod
from typing import List, Optional
import uuid
from app.schemas.retrieval import VectorSearchResult


class BaseRetriever(ABC):
    """Abstract interface defining the retrieval contract for RAG pipelines."""

    @abstractmethod
    async def retrieve(
        self,
        query: str,
        top_k: int = 5,
        document_id: Optional[uuid.UUID] = None,
        min_similarity: Optional[float] = None,
    ) -> List[VectorSearchResult]:
        """
        Retrieve candidate chunks ranked by relevance to the query.
        
        Args:
            query: Natural language query string.
            top_k: Maximum candidate count to return.
            document_id: Optional UUID scoping retrieval to a specific document.
            min_similarity: Optional similarity threshold filtering out low-scoring candidates.
            
        Returns:
            List of ranked VectorSearchResult objects.
        """
        pass
