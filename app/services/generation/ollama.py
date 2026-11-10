"""Ollama local LLM provider integration using asynchronous HTTP."""

import time
from typing import Optional
import httpx
from app.core.config import get_settings
from app.core.errors import LLMGenerationError, LLMProviderUnavailableError
from app.core.logging import get_logger
from app.services.generation.base import BaseLLMProvider, LLMGenerationResult, LLMUsage

logger = get_logger(__name__)


class OllamaProvider(BaseLLMProvider):
    """
    Local LLM provider integration communicating with Ollama REST API.
    
    Uses httpx.AsyncClient to execute asynchronous chat completions with
    configurable timeouts, temperature=0.0 determinism, and structured error handling.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ):
        settings = get_settings()
        self._base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self._model_name = model_name or settings.LLM_MODEL
        self._timeout_seconds = timeout_seconds or settings.LLM_TIMEOUT_SECONDS

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model_name

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> LLMGenerationResult:
        """Execute chat completion via Ollama /api/chat endpoint."""
        settings = get_settings()
        effective_temp = temperature if temperature is not None else settings.LLM_TEMPERATURE
        effective_max_tokens = max_tokens or settings.LLM_MAX_TOKENS

        endpoint = f"{self._base_url}/api/chat"
        payload = {
            "model": self._model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": effective_temp,
                "num_predict": effective_max_tokens,
            },
        }

        start_time = time.perf_counter()

        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(endpoint, json=payload)

            if response.status_code != 200:
                raise LLMGenerationError(
                    f"Ollama API returned HTTP {response.status_code}: {response.text}",
                    details={"status_code": response.status_code, "model": self._model_name},
                )

            data = response.json()
            message = data.get("message", {})
            text = message.get("content", "").strip()

            prompt_tokens = data.get("prompt_eval_count")
            completion_tokens = data.get("eval_count")
            total_tokens = None
            if prompt_tokens is not None and completion_tokens is not None:
                total_tokens = prompt_tokens + completion_tokens

            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

            return LLMGenerationResult(
                text=text,
                provider="ollama",
                model=self._model_name,
                usage=LLMUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                ),
                latency_ms=latency_ms,
            )

        except httpx.ConnectError as exc:
            logger.error(f"Cannot connect to Ollama at '{self._base_url}': {exc}")
            raise LLMProviderUnavailableError(
                provider="ollama",
                message=f"Could not connect to Ollama at '{self._base_url}'. Verify the Ollama service is running.",
                details={"base_url": self._base_url, "error": str(exc)},
            ) from exc

        except httpx.TimeoutException as exc:
            logger.error(f"Ollama generation timed out after {self._timeout_seconds}s: {exc}")
            raise LLMGenerationError(
                f"Ollama generation timed out after {self._timeout_seconds} seconds.",
                details={"timeout_seconds": self._timeout_seconds, "model": self._model_name},
            ) from exc

        except Exception as exc:
            if isinstance(exc, (LLMGenerationError, LLMProviderUnavailableError)):
                raise exc
            logger.exception(f"Unexpected error during Ollama generation: {exc}")
            raise LLMGenerationError(
                f"Failed to generate answer via Ollama: {str(exc)}",
                details={"model": self._model_name},
            ) from exc

