"""Sentence Transformers local embedding provider implementation."""

import asyncio
from typing import List, Optional
import numpy as np
from app.core.errors import EmbeddingError
from app.core.logging import get_logger
from app.services.embeddings.base import BaseEmbeddingProvider

logger = get_logger(__name__)


class SentenceTransformerEmbeddingProvider(BaseEmbeddingProvider):
    """
    Local embedding provider utilizing the sentence-transformers library.
    
    Generates unit-normalized dense vectors and executes batch encoding
    in an asynchronous worker thread to avoid blocking the event loop.
    """

    def __init__(
        self,
        model_name: str = "all-MiniLM-L6-v2",
        expected_dimension: int = 384,
        batch_size: int = 32,
    ):
        self._model_name = model_name
        self._expected_dimension = expected_dimension
        self._batch_size = batch_size
        self._model = None
        self._actual_dimension = None

        self._load_model()

    def _load_model(self) -> None:
        """Initialize and validate the SentenceTransformer model instance."""
        try:
            from sentence_transformers import SentenceTransformer

            logger.info(f"Loading SentenceTransformer model '{self._model_name}'...")
            # Try loading cached/local weights first, then fallback
            try:
                self._model = SentenceTransformer(self._model_name, local_files_only=True)
            except Exception:
                self._model = SentenceTransformer(self._model_name)

            # Discover and validate actual vector dimension from model architecture
            if hasattr(self._model, "get_embedding_dimension"):
                dim = self._model.get_embedding_dimension()
            elif hasattr(self._model, "get_sentence_embedding_dimension"):
                dim = self._model.get_sentence_embedding_dimension()
            else:
                dim = None
            if dim is None:
                # Probe with sample text
                sample = self._model.encode("probe", normalize_embeddings=True)
                dim = len(sample)

            self._actual_dimension = int(dim)

            if self._expected_dimension and self._actual_dimension != self._expected_dimension:
                raise EmbeddingError(
                    f"Model dimension mismatch: configuration specifies {self._expected_dimension}, "
                    f"but model '{self._model_name}' produces {self._actual_dimension} dimensions.",
                    details={
                        "expected_dimension": self._expected_dimension,
                        "actual_dimension": self._actual_dimension,
                        "model": self._model_name,
                    },
                )

            logger.info(
                f"SentenceTransformer '{self._model_name}' initialized successfully "
                f"(dimension={self._actual_dimension}, batch_size={self._batch_size})"
            )

        except Exception as exc:
            if isinstance(exc, EmbeddingError):
                raise exc
            logger.exception(f"Failed to load SentenceTransformer model '{self._model_name}': {exc}")
            raise EmbeddingError(
                f"Failed to initialize embedding model '{self._model_name}': {str(exc)}",
                details={"model": self._model_name},
            ) from exc

    @property
    def provider_name(self) -> str:
        return "sentence-transformers"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._actual_dimension

    def _encode_sync(self, texts: List[str]) -> List[List[float]]:
        """Synchronous batch encoding executed within a worker thread."""
        if not texts:
            return []

        all_embeddings: List[List[float]] = []

        # Process in batches to control memory footprint
        for i in range(0, len(texts), self._batch_size):
            batch = texts[i : i + self._batch_size]
            encoded = self._model.encode(
                batch,
                batch_size=len(batch),
                show_progress_bar=False,
                normalize_embeddings=True,  # L2 normalization for cosine similarity
                convert_to_numpy=True,
            )

            # Validate dimensions
            if isinstance(encoded, np.ndarray):
                if encoded.ndim == 1:
                    encoded = np.expand_dims(encoded, axis=0)
                for vector in encoded:
                    vec_list = vector.tolist()
                    if len(vec_list) != self._actual_dimension:
                        raise EmbeddingError(
                            f"Generated vector dimension ({len(vec_list)}) does not match expected ({self._actual_dimension})"
                        )
                    all_embeddings.append(vec_list)
            else:
                for vector in encoded:
                    all_embeddings.append(list(vector))

        if len(all_embeddings) != len(texts):
            raise EmbeddingError(
                f"Output embedding count ({len(all_embeddings)}) does not match input count ({len(texts)})"
            )

        return all_embeddings

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Asynchronously compute dense vector embeddings in batches."""
        if not texts:
            return []

        # Offload synchronous PyTorch model computation to worker thread pool
        try:
            return await asyncio.to_thread(self._encode_sync, texts)
        except Exception as exc:
            if isinstance(exc, EmbeddingError):
                raise exc
            logger.exception(f"Batch embedding generation failed: {exc}")
            raise EmbeddingError(
                f"Batch embedding generation failed: {str(exc)}",
                details={"batch_count": len(texts)},
            ) from exc

    async def embed_query(self, text: str) -> List[float]:
        """Asynchronously compute dense vector embedding for a single query string."""
        if not text or not text.strip():
            raise EmbeddingError("Cannot generate embedding for empty query text.")

        results = await self.embed_texts([text])
        return results[0]

