"""Abstract base class for vector embedding providers."""

from abc import ABC, abstractmethod
from typing import List


class BaseEmbeddingProvider(ABC):
    """Abstract interface defining the contract for all embedding providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Name of the embedding service provider."""
        pass

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the active embedding model."""
        pass

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Dimensionality of vectors output by the model."""
        pass

    @abstractmethod
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """
        Generate dense vector embeddings for a list of text strings in batches.
        
        Preserves input ordering and mapping. Returns empty list if texts is empty.
        """
        pass

    @abstractmethod
    async def embed_query(self, text: str) -> List[float]:
        """Generate a single dense vector embedding for a search query string."""
        pass

