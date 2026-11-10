"""Grounded generation services package."""

from app.services.generation.base import BaseLLMProvider, LLMGenerationResult, LLMUsage
from app.services.generation.context import AssembledContext, ContextAssembler
from app.services.generation.factory import get_llm_provider, set_llm_provider
from app.services.generation.mock import MockLLMProvider
from app.services.generation.ollama import OllamaProvider
from app.services.generation.openai import OpenAICompatibleProvider
from app.services.generation.prompts import (
    DEFAULT_REFUSAL_RESPONSE,
    GROUNDING_SYSTEM_PROMPT,
    build_user_prompt,
    is_refusal_response,
)
from app.services.generation.rag import RAGGenerator

__all__ = [
    "BaseLLMProvider",
    "LLMGenerationResult",
    "LLMUsage",
    "OllamaProvider",
    "OpenAICompatibleProvider",
    "MockLLMProvider",
    "get_llm_provider",
    "set_llm_provider",
    "ContextAssembler",
    "AssembledContext",
    "RAGGenerator",
    "DEFAULT_REFUSAL_RESPONSE",
    "GROUNDING_SYSTEM_PROMPT",
    "build_user_prompt",
    "is_refusal_response",
]

