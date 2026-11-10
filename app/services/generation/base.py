"""Abstract base class for LLM providers."""

from abc import ABC, abstractmethod
from typing import Optional
from pydantic import BaseModel, Field


class LLMUsage(BaseModel):
    """Token consumption reported by an LLM provider."""

    prompt_tokens: Optional[int] = Field(None, description="Prompt/context token count")
    completion_tokens: Optional[int] = Field(None, description="Completion/generated token count")
    total_tokens: Optional[int] = Field(None, description="Total tokens consumed")


class LLMGenerationResult(BaseModel):
    """Normalized response returned by any LLM provider backend."""

    text: str = Field(..., description="Generated text completion")
    provider: str = Field(..., description="Provider name identifier")
    model: str = Field(..., description="Model identifier")
    usage: Optional[LLMUsage] = Field(None, description="Token usage details")
    latency_ms: float = Field(..., description="Provider inference latency in milliseconds")


class BaseLLMProvider(ABC):
    """Abstract interface for LLM provider implementations."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Name of the LLM provider service."""
        pass

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Name of the active model."""
        pass

    @abstractmethod
    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> LLMGenerationResult:
        """
        Execute grounded generation against the LLM provider.

        Args:
            system_prompt: Grounding instructions and behavioral constraints.
            user_prompt: Formatted question and retrieved evidence blocks.
            temperature: Sampling temperature (default 0.0 for deterministic factual answers).
            max_tokens: Maximum tokens to generate.

        Returns:
            LLMGenerationResult with generated text, metadata, and timing.
        """
        pass

