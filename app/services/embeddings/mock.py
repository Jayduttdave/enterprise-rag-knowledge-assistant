"""Mock embedding provider for ultra-fast, deterministic testing."""

import hashlib
import math
from typing import List
from app.core.errors import EmbeddingError
from app.services.embeddings.base import BaseEmbeddingProvider


class MockEmbeddingProvider(BaseEmbeddingProvider):
    """
    Deterministic mock embedding provider.
    
    Generates reproducible unit-normalized vectors based on MD5/SHA256 hashes
    of input texts without requiring heavy deep learning runtimes.
    """

    def __init__(self, dimension: int = 384, model_name: str = "mock-minilm-384"):
        self._dimension = dimension
        self._model_name = model_name

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def _generate_vector(self, text: str) -> List[float]:
        """Generate a deterministic unit-normalized pseudo-vector from text hash."""
        seed = hashlib.sha256(text.encode("utf-8")).digest()
        raw = []
        for i in range(self._dimension):
            byte_val = seed[i % len(seed)]
            # Map byte [0, 255] to float in [-1.0, 1.0] with sin modulation
            val = math.sin((byte_val + i) * 0.17)
            raw.append(val)

        # L2 normalize
        norm = math.sqrt(sum(x * x for x in raw))
        if norm == 0.0:
            norm = 1.0
        return [round(x / norm, 6) for x in raw]

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        return [self._generate_vector(t) for t in texts]

    async def embed_query(self, text: str) -> List[float]:
        if not text or not text.strip():
            raise EmbeddingError("Cannot generate embedding for empty query text.")
        return self._generate_vector(text)

