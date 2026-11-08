"""Factory and singleton lifecycle manager for embedding providers."""

from typing import Optional
from app.core.config import get_settings
from app.core.errors import EmbeddingError
from app.core.logging import get_logger
from app.services.embeddings.base import BaseEmbeddingProvider
from app.services.embeddings.mock import MockEmbeddingProvider
from app.services.embeddings.sentence_transformer import SentenceTransformerEmbeddingProvider

logger = get_logger(__name__)

_active_provider: Optional[BaseEmbeddingProvider] = None


def get_embedding_provider() -> BaseEmbeddingProvider:
    """
    Retrieve or initialize the singleton embedding provider instance.
    
    The model is loaded once and cached in memory across all requests.
    """
    global _active_provider
    if _active_provider is not None:
        return _active_provider

    settings = get_settings()
    provider_type = settings.EMBEDDING_PROVIDER.lower().replace("_", "-").strip()

    logger.info(
        f"Initializing embedding provider '{provider_type}' "
        f"[model={settings.EMBEDDING_MODEL}, dim={settings.EMBEDDING_DIMENSION}]"
    )

    if provider_type in ("sentence-transformers", "sentencetransformers"):
        _active_provider = SentenceTransformerEmbeddingProvider(
            model_name=settings.EMBEDDING_MODEL,
            expected_dimension=settings.EMBEDDING_DIMENSION,
            batch_size=settings.EMBEDDING_BATCH_SIZE,
        )
    elif provider_type == "mock":
        _active_provider = MockEmbeddingProvider(
            dimension=settings.EMBEDDING_DIMENSION,
            model_name=settings.EMBEDDING_MODEL,
        )
    else:
        raise EmbeddingError(
            f"Unsupported embedding provider: '{settings.EMBEDDING_PROVIDER}'. "
            f"Supported providers: sentence-transformers, mock",
            details={"provider": settings.EMBEDDING_PROVIDER},
        )

    return _active_provider


def set_embedding_provider(provider: Optional[BaseEmbeddingProvider]) -> None:
    """Override active provider instance (primarily utilized in unit test fixtures)."""
    global _active_provider
    _active_provider = provider


def reset_embedding_provider() -> None:
    """Reset the singleton provider cache."""
    global _active_provider
    _active_provider = None

