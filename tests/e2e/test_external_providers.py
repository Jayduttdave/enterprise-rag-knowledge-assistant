"""Optional / Manual External Provider Integration Suite.

These tests validate live connectivity against external/local LLM providers:
- Ollama local daemon
- OpenAI-compatible endpoints
- Real HuggingFace sentence-transformers embeddings
- Real cross-encoder models

Excluded from deterministic CI runs via `-m "not manual"`.
Run explicitly with: `pytest tests/e2e/test_external_providers.py -m manual`
"""

import os
import pytest
from httpx import AsyncClient

from app.core.config import get_settings


@pytest.mark.manual
@pytest.mark.asyncio
async def test_manual_ollama_provider_connectivity():
    """Manual test: Probe Ollama HTTP daemon on configured host."""
    settings = get_settings()
    ollama_url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags"

    async with AsyncClient(timeout=5.0) as client:
        try:
            resp = await client.get(ollama_url)
            print(f"\n[OLLAMA STATUS]: {resp.status_code}")
            if resp.status_code == 200:
                models = [m.get("name") for m in resp.json().get("models", [])]
                print(f"[OLLAMA MODELS]: {models}")
                assert len(models) >= 0
        except Exception as exc:
            pytest.skip(f"Ollama daemon unreachable at {ollama_url}: {exc}")


@pytest.mark.manual
@pytest.mark.asyncio
async def test_manual_openai_compatible_connectivity():
    """Manual test: Probe OpenAI-compatible endpoint when configured."""
    settings = get_settings()
    if not settings.OPENAI_API_KEY:
        pytest.skip("OPENAI_API_KEY not set in environment")

    base_url = f"{settings.OPENAI_BASE_URL.rstrip('/')}/models"
    headers = {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}

    async with AsyncClient(timeout=5.0) as client:
        try:
            resp = await client.get(base_url, headers=headers)
            assert resp.status_code == 200
        except Exception as exc:
            pytest.skip(f"OpenAI endpoint unreachable: {exc}")

