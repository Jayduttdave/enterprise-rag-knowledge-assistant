"""Factory and lifecycle management for LLM providers."""

from typing import Optional
from app.core.config import get_settings
from app.core.errors import LLMGenerationError
from app.core.logging import get_logger
from app.services.generation.base import BaseLLMProvider
from app.services.generation.mock import MockLLMProvider
from app.services.generation.ollama import OllamaProvider
from app.services.generation.openai import OpenAICompatibleProvider

logger = get_logger(__name__)

_active_llm_provider: Optional[BaseLLMProvider] = None


def get_llm_provider() -> BaseLLMProvider:
    """
    Retrieve or initialize the active LLM provider singleton instance.
    
    Reuses connection pools and client sessions across requests.
    """
    global _active_llm_provider
    if _active_llm_provider is not None:
        return _active_llm_provider

    settings = get_settings()
    provider_type = (settings.LLM_PROVIDER or "ollama").lower().strip()

    logger.info(f"Initializing LLM provider '{provider_type}' [model={settings.LLM_MODEL}]...")

    if provider_type == "ollama":
        _active_llm_provider = OllamaProvider(
            base_url=settings.OLLAMA_BASE_URL,
            model_name=settings.LLM_MODEL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )
    elif provider_type == "openai":
        _active_llm_provider = OpenAICompatibleProvider(
            base_url=settings.OPENAI_API_BASE,
            api_key=settings.OPENAI_API_KEY,
            model_name=settings.LLM_MODEL,
            is_azure=False,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )
    elif provider_type in ("azure_openai", "azure-openai", "azure"):
        _active_llm_provider = OpenAICompatibleProvider(
            is_azure=True,
            azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
            azure_deployment=settings.AZURE_OPENAI_DEPLOYMENT_NAME,
            azure_api_key=settings.AZURE_OPENAI_API_KEY,
            azure_api_version=settings.AZURE_OPENAI_API_VERSION,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )
    elif provider_type == "mock":
        _active_llm_provider = MockLLMProvider(
            model_name="mock-llama3:8b",
        )
    else:
        raise LLMGenerationError(
            f"Unsupported LLM provider: '{provider_type}'. Supported: ollama, openai, azure_openai, mock",
            details={"provider": provider_type},
        )

    return _active_llm_provider


def set_llm_provider(provider: Optional[BaseLLMProvider]) -> None:
    """Override active LLM provider instance (primarily used in test fixtures)."""
    global _active_llm_provider
    _active_llm_provider = provider

