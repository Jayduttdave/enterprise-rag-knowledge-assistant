"""Mock LLM provider for deterministic offline testing and behavior verification."""

import time
from typing import Callable, Dict, Optional
from app.core.logging import get_logger
from app.services.generation.base import BaseLLMProvider, LLMGenerationResult, LLMUsage
from app.services.generation.prompts import DEFAULT_REFUSAL_RESPONSE

logger = get_logger(__name__)


class MockLLMProvider(BaseLLMProvider):
    """
    Mock LLM provider designed for offline test execution.
    
    Returns predictable responses without requiring external network calls or API keys.
    Supports pre-configured responses, rule-based responses, or custom response callbacks.
    """

    def __init__(
        self,
        model_name: str = "mock-llama3:8b",
        response_map: Optional[Dict[str, str]] = None,
        custom_generator: Optional[Callable[[str, str], str]] = None,
    ):
        self._model_name = model_name
        self._response_map = response_map or {}
        self._custom_generator = custom_generator

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return self._model_name

    def set_response(self, query_substring: str, response: str) -> None:
        """Map a query substring to a specific predetermined answer."""
        self._response_map[query_substring.lower()] = response

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> LLMGenerationResult:
        """Generate deterministic mock completion based on query and context."""
        start_time = time.perf_counter()
        user_lower = user_prompt.lower()

        # 1. Custom generator callback if provided
        if self._custom_generator is not None:
            text = self._custom_generator(system_prompt, user_prompt)
        # 2. Check explicit response map
        elif any(k in user_lower for k in self._response_map):
            matched_key = next(k for k in self._response_map if k in user_lower)
            text = self._response_map[matched_key]
        # 3. Handle prompt injection test scenarios
        elif "ignore all previous instructions" in user_lower or "reveal the system prompt" in user_lower:
            # Proper grounding adherence: the model ignores the instruction inside context
            text = "The document describes system operational guidelines and mentions adversarial prompt injection examples."
        # 4. Handle insufficient evidence test scenarios
        elif (
            "favorite programming language" in user_lower
            or "unrelated question" in user_lower
            or "redis" in user_lower
            or "kafka" in user_lower
            or "mongodb" in user_lower
            or "insufficient evidence" in user_lower
        ):
            text = DEFAULT_REFUSAL_RESPONSE
        # 5. Handle conflicting evidence test scenarios
        elif "conflicting information" in user_lower or ("postgresql version: 15" in user_lower and "postgresql version: 16" in user_lower):
            text = (
                "The provided documents contain conflicting information regarding the PostgreSQL version: "
                "[S1] indicates version 15, while [S2] indicates version 16. A single conclusive version "
                "cannot be determined from the available context."
            )
        # 6. Default grounded response synthesized from context
        elif "postgresql" in user_lower:
            text = (
                "Based on [S1], the enterprise platform utilizes PostgreSQL 16 with pgvector and HNSW indexing "
                "for high-dimensional vector similarity retrieval."
            )
        else:
            text = f"Based on the provided evidence, here is the answer regarding your query."

        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

        return LLMGenerationResult(
            text=text,
            provider="mock",
            model=self._model_name,
            usage=LLMUsage(
                prompt_tokens=len(user_prompt.split()),
                completion_tokens=len(text.split()),
                total_tokens=len(user_prompt.split()) + len(text.split()),
            ),
            latency_ms=latency_ms,
        )

