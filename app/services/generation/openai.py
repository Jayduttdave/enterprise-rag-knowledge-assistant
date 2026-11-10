"""OpenAI and Azure OpenAI compatible LLM provider integration using asynchronous HTTP."""

import time
from typing import Optional
import httpx
from app.core.config import get_settings
from app.core.errors import LLMGenerationError, LLMProviderUnavailableError
from app.core.logging import get_logger
from app.services.generation.base import BaseLLMProvider, LLMGenerationResult, LLMUsage

logger = get_logger(__name__)


class OpenAICompatibleProvider(BaseLLMProvider):
    """
    Provider implementation for OpenAI-compatible REST endpoints.
    
    Supports OpenAI API, Azure OpenAI Service, vLLM, and self-hosted inference servers.
    Operates strictly via asynchronous HTTP with connection pooling and timeouts.
    Never logs or exposes API keys.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        is_azure: bool = False,
        azure_endpoint: Optional[str] = None,
        azure_deployment: Optional[str] = None,
        azure_api_version: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ):
        settings = get_settings()
        self._is_azure = is_azure or (settings.LLM_PROVIDER.lower() == "azure_openai")
        self._timeout_seconds = timeout_seconds or settings.LLM_TIMEOUT_SECONDS

        if self._is_azure:
            self._endpoint = (azure_endpoint or settings.AZURE_OPENAI_ENDPOINT).rstrip("/")
            self._api_key = api_key or settings.AZURE_OPENAI_API_KEY
            self._deployment = azure_deployment or settings.AZURE_OPENAI_DEPLOYMENT_NAME or settings.LLM_MODEL
            self._api_version = azure_api_version or settings.AZURE_OPENAI_API_VERSION
            self._model_name = self._deployment
            self._url = f"{self._endpoint}/openai/deployments/{self._deployment}/chat/completions?api-version={self._api_version}"
        else:
            self._base_url = (base_url or settings.OPENAI_API_BASE).rstrip("/")
            self._api_key = api_key or settings.OPENAI_API_KEY
            self._model_name = model_name or settings.LLM_MODEL
            self._url = f"{self._base_url}/chat/completions"

    @property
    def provider_name(self) -> str:
        return "azure_openai" if self._is_azure else "openai"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_headers(self) -> dict:
        """Construct secure authorization headers without logging credentials."""
        if self._is_azure:
            return {
                "api-key": self._api_key,
                "Content-Type": "application/json",
            }
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> LLMGenerationResult:
        """Execute chat completion against the OpenAI-compatible endpoint."""
        settings = get_settings()
        effective_temp = temperature if temperature is not None else settings.LLM_TEMPERATURE
        effective_max_tokens = max_tokens or settings.LLM_MAX_TOKENS

        if not self._api_key:
            raise LLMGenerationError(
                f"Missing API key for provider '{self.provider_name}'. Configure in environment.",
                details={"provider": self.provider_name},
            )

        payload = {
            "model": self._model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": effective_temp,
            "max_tokens": effective_max_tokens,
        }

        start_time = time.perf_counter()

        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(self._url, json=payload, headers=self._get_headers())

            if response.status_code != 200:
                raise LLMGenerationError(
                    f"{self.provider_name.capitalize()} API returned HTTP {response.status_code}: {response.text}",
                    details={"status_code": response.status_code, "provider": self.provider_name},
                )

            data = response.json()
            choices = data.get("choices", [])
            if not choices:
                raise LLMGenerationError("No choices returned from LLM provider.")

            text = choices[0].get("message", {}).get("content", "").strip()

            usage_dict = data.get("usage", {})
            prompt_tokens = usage_dict.get("prompt_tokens")
            completion_tokens = usage_dict.get("completion_tokens")
            total_tokens = usage_dict.get("total_tokens")

            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

            return LLMGenerationResult(
                text=text,
                provider=self.provider_name,
                model=self._model_name,
                usage=LLMUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                ),
                latency_ms=latency_ms,
            )

        except httpx.ConnectError as exc:
            logger.error(f"Cannot connect to {self.provider_name} endpoint: {exc}")
            raise LLMProviderUnavailableError(
                provider=self.provider_name,
                message=f"Could not connect to {self.provider_name} API endpoint.",
                details={"error": str(exc)},
            ) from exc

        except httpx.TimeoutException as exc:
            logger.error(f"{self.provider_name} request timed out after {self._timeout_seconds}s: {exc}")
            raise LLMGenerationError(
                f"{self.provider_name.capitalize()} request timed out after {self._timeout_seconds} seconds.",
                details={"timeout_seconds": self._timeout_seconds},
            ) from exc

        except Exception as exc:
            if isinstance(exc, (LLMGenerationError, LLMProviderUnavailableError)):
                raise exc
            logger.exception(f"Unexpected error during {self.provider_name} generation: {exc}")
            raise LLMGenerationError(
                f"Generation failed via {self.provider_name}: {str(exc)}",
                details={"provider": self.provider_name},
            ) from exc

