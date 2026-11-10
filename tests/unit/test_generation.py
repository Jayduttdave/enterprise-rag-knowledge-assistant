"""Unit tests for LLM provider abstraction, Ollama/OpenAI clients, and RAGGenerator orchestration."""

from unittest.mock import AsyncMock, MagicMock, patch
import uuid
import httpx
import pytest
from app.core.errors import LLMGenerationError, LLMProviderUnavailableError, QueryValidationError
from app.schemas.rag import AskResponse
from app.schemas.retrieval import RerankedSearchResponse, RerankedSearchResult
from app.services.generation.base import LLMGenerationResult, LLMUsage
from app.services.generation.factory import get_llm_provider, set_llm_provider
from app.services.generation.mock import MockLLMProvider
from app.services.generation.ollama import OllamaProvider
from app.services.generation.openai import OpenAICompatibleProvider
from app.services.generation.rag import RAGGenerator


def make_reranked_candidate(chunk_id: uuid.UUID, doc_id: uuid.UUID, content: str) -> RerankedSearchResult:
    return RerankedSearchResult(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_filename="doc.txt",
        content=content,
        page_number=1,
        chunk_index=0,
        token_count=10,
        score=4.5,
        rerank_score=4.5,
        rrf_score=0.032,
        sources=["vector", "lexical"],
    )


# ==============================================================================
# 1. MockLLMProvider Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_mock_llm_provider_generation():
    """Verify MockLLMProvider returns deterministic output and telemetry."""
    provider = MockLLMProvider(model_name="mock-model")
    provider.set_response("database", "We use PostgreSQL 16.")

    result = await provider.generate(
        system_prompt="system",
        user_prompt="What database is used?",
    )

    assert isinstance(result, LLMGenerationResult)
    assert result.text == "We use PostgreSQL 16."
    assert result.provider == "mock"
    assert result.model == "mock-model"
    assert result.latency_ms >= 0.0
    assert result.usage is not None
    assert result.usage.total_tokens is not None


# ==============================================================================
# 2. OllamaProvider Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_ollama_provider_successful_generation():
    """Verify OllamaProvider parses /api/chat JSON response correctly."""
    provider = OllamaProvider(base_url="http://localhost:11434", model_name="llama3:8b")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "message": {"content": "PostgreSQL 16 is deployed."},
        "prompt_eval_count": 50,
        "eval_count": 12,
    }

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=mock_resp):
        res = await provider.generate(system_prompt="sys", user_prompt="user")
        assert res.text == "PostgreSQL 16 is deployed."
        assert res.provider == "ollama"
        assert res.model == "llama3:8b"
        assert res.usage.prompt_tokens == 50
        assert res.usage.completion_tokens == 12
        assert res.usage.total_tokens == 62


@pytest.mark.asyncio
async def test_ollama_provider_connection_failure():
    """Verify connection refusal raises structured LLMProviderUnavailableError."""
    provider = OllamaProvider(base_url="http://invalid-host:11434")

    with patch("httpx.AsyncClient.post", side_effect=httpx.ConnectError("Connection refused")):
        with pytest.raises(LLMProviderUnavailableError) as exc:
            await provider.generate(system_prompt="sys", user_prompt="user")
        assert "Could not connect to Ollama" in str(exc.value)


@pytest.mark.asyncio
async def test_ollama_provider_timeout_failure():
    """Verify request timeout raises LLMGenerationError."""
    provider = OllamaProvider(base_url="http://localhost:11434", timeout_seconds=1.0)

    with patch("httpx.AsyncClient.post", side_effect=httpx.TimeoutException("Timeout")):
        with pytest.raises(LLMGenerationError) as exc:
            await provider.generate(system_prompt="sys", user_prompt="user")
        assert "timed out" in str(exc.value)


# ==============================================================================
# 3. OpenAICompatibleProvider Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_openai_provider_missing_key_raises_error():
    """Verify missing API key raises LLMGenerationError."""
    provider = OpenAICompatibleProvider(api_key="", is_azure=False)
    with pytest.raises(LLMGenerationError) as exc:
        await provider.generate(system_prompt="sys", user_prompt="user")
    assert "Missing API key" in str(exc.value)


@pytest.mark.asyncio
async def test_openai_provider_successful_generation():
    """Verify OpenAICompatibleProvider sends auth header and parses response."""
    provider = OpenAICompatibleProvider(
        base_url="https://api.openai.com/v1",
        api_key="sk-test-key",
        model_name="gpt-4o-mini",
        is_azure=False,
    )

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": "PostgreSQL 16 with pgvector."}}],
        "usage": {"prompt_tokens": 80, "completion_tokens": 15, "total_tokens": 95},
    }

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=mock_resp) as mock_post:
        res = await provider.generate(system_prompt="sys", user_prompt="user")
        assert res.text == "PostgreSQL 16 with pgvector."
        assert res.provider == "openai"
        assert res.model == "gpt-4o-mini"
        assert res.usage.total_tokens == 95

        # Verify bearer token was sent
        headers = mock_post.call_args[1]["headers"]
        assert headers["Authorization"] == "Bearer sk-test-key"


# ==============================================================================
# 4. Factory Singleton Lifecycle Tests
# ==============================================================================


def test_factory_singleton_lifecycle():
    """Verify get_llm_provider returns cached singleton instance."""
    set_llm_provider(None)
    p1 = get_llm_provider()
    p2 = get_llm_provider()
    assert p1 is p2
    set_llm_provider(None)


# ==============================================================================
# 5. RAGGenerator Orchestrator Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_rag_generator_empty_retrieval_short_circuits_refusal():
    """
    CRITICAL BEHAVIOR:
    When retrieval returns 0 candidates, LLM provider MUST NOT be called!
    System directly returns structured refusal response.
    """
    mock_db = AsyncMock()
    mock_retriever = AsyncMock()
    mock_retriever.search.return_value = RerankedSearchResponse(
        query="unknown topic",
        total_results=0,
        results=[],
        latency_ms=10.0,
    )
    mock_llm = AsyncMock()
    mock_llm.provider_name = "mock"
    mock_llm.model_name = "mock-model"

    generator = RAGGenerator(
        db=mock_db,
        reranked_retriever=mock_retriever,
        llm_provider=mock_llm,
    )

    resp = await generator.answer("unknown topic")

    assert isinstance(resp, AskResponse)
    assert "don't have enough information" in resp.answer.lower()
    assert resp.evidence_sufficient is False
    assert resp.sources == []
    # Verify LLM was NEVER called
    mock_llm.generate.assert_not_called()


@pytest.mark.asyncio
async def test_rag_generator_successful_grounded_answer():
    """Verify end-to-end RAGGenerator orchestration with evidence and source provenance."""
    doc_id = uuid.uuid4()
    c1_id = uuid.uuid4()

    mock_db = AsyncMock()
    mock_retriever = AsyncMock()
    cand = make_reranked_candidate(c1_id, doc_id, "The platform uses PostgreSQL 16.")
    mock_retriever.search.return_value = RerankedSearchResponse(
        query="What database is used?",
        total_results=1,
        results=[cand],
        latency_ms=15.0,
    )

    mock_llm = AsyncMock()
    mock_llm.provider_name = "mock"
    mock_llm.model_name = "mock-model"
    mock_llm.generate.return_value = LLMGenerationResult(
        text="Based on [S1], the platform utilizes PostgreSQL 16.",
        provider="mock",
        model="mock-model",
        usage=LLMUsage(prompt_tokens=40, completion_tokens=15, total_tokens=55),
        latency_ms=50.0,
    )

    generator = RAGGenerator(
        db=mock_db,
        reranked_retriever=mock_retriever,
        llm_provider=mock_llm,
    )

    resp = await generator.answer("What database is used?")

    assert resp.answer == "Based on [S1], the platform utilizes PostgreSQL 16."
    assert resp.evidence_sufficient is True
    assert len(resp.sources) == 1
    assert resp.sources[0].source_id == "S1"
    assert resp.sources[0].chunk_id == c1_id
    assert resp.provider == "mock"
    assert resp.token_usage.total_tokens == 55


@pytest.mark.asyncio
async def test_rag_generator_input_validation():
    """Verify empty or whitespace queries raise QueryValidationError."""
    generator = RAGGenerator(db=AsyncMock())
    with pytest.raises(QueryValidationError):
        await generator.answer("")

    with pytest.raises(QueryValidationError):
        await generator.answer("   \n\t  ")

    with pytest.raises(QueryValidationError):
        await generator.answer("valid query", top_k=0)

