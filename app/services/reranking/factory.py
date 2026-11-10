"""Factory and lifecycle manager for cross-encoder rerankers."""

from typing import Optional
from app.core.config import get_settings
from app.core.errors import RerankingError
from app.core.logging import get_logger
from app.services.reranking.base import BaseReranker
from app.services.reranking.cross_encoder import CrossEncoderReranker
from app.services.reranking.mock import MockReranker

logger = get_logger(__name__)

_active_reranker: Optional[BaseReranker] = None


def get_reranker() -> BaseReranker:
    """
    Retrieve or initialize the singleton cross-encoder reranker instance.
    
    The model is loaded once and cached in memory across all requests,
    preventing per-request model re-initialization.
    """
    global _active_reranker
    if _active_reranker is not None:
        return _active_reranker

    settings = get_settings()
    provider_type = (settings.RERANKER_PROVIDER or "cross-encoder").lower().strip()

    logger.info(
        f"Initializing reranker provider '{provider_type}' "
        f"[model={settings.RERANKER_MODEL_NAME}, batch_size={settings.RERANKER_BATCH_SIZE}, device={settings.RERANKER_DEVICE}]"
    )

    if provider_type in ("cross-encoder", "crossencoder", "sentence-transformers"):
        _active_reranker = CrossEncoderReranker(
            model_name=settings.RERANKER_MODEL_NAME,
            batch_size=settings.RERANKER_BATCH_SIZE,
            max_length=settings.RERANKER_MAX_LENGTH,
            device=settings.RERANKER_DEVICE,
        )
    elif provider_type == "mock":
        _active_reranker = MockReranker(
            model_name="mock-cross-encoder",
        )
    else:
        raise RerankingError(
            f"Unsupported reranker provider: '{provider_type}'. "
            f"Supported providers: cross-encoder, mock",
            details={"provider": provider_type},
        )

    return _active_reranker


def set_reranker(reranker: Optional[BaseReranker]) -> None:
    """Override active reranker instance (primarily used in test fixtures)."""
    global _active_reranker
    _active_reranker = reranker

