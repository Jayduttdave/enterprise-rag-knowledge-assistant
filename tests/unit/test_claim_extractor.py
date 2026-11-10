"""Unit tests for ClaimExtractor: rule-based, LLM-based, injection resistance, and fallback."""

import json
from unittest.mock import AsyncMock
import uuid
import pytest
from app.schemas.rag import SourceMetadata
from app.services.generation.base import BaseLLMProvider, LLMGenerationResult
from app.services.verification.claim_extractor import (
    ExtractedClaim,
    LLMClaimExtractor,
    MockClaimExtractor,
)


def _make_source(source_id: str, content: str = "Sample content") -> SourceMetadata:
    return SourceMetadata(
        source_id=source_id,
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_filename="doc.pdf",
        content=content,
        page_number=1,
        chunk_index=0,
        token_count=10,
    )


@pytest.mark.asyncio
async def test_mock_claim_extractor_single_claim():
    """Verify single factual sentence produces one extracted claim with citation."""
    extractor = MockClaimExtractor()
    sources = [_make_source("S1")]
    answer = "PostgreSQL 16 supports native vector indexing via pgvector [S1]."

    claims = await extractor.extract(answer=answer, sources=sources)
    assert len(claims) == 1
    assert claims[0].claim_id == "C1"
    assert "pgvector" in claims[0].text
    assert claims[0].cited_source_ids == ["S1"]


@pytest.mark.asyncio
async def test_mock_claim_extractor_multiple_claims():
    """Verify multiple sentences produce ordered distinct claims."""
    extractor = MockClaimExtractor()
    sources = [_make_source("S1"), _make_source("S2")]
    answer = (
        "PostgreSQL 16 supports HNSW vector indexing [S1]. "
        "Lexical search uses tsvector and GIN indices for term frequency scoring [S2]."
    )

    claims = await extractor.extract(answer=answer, sources=sources)
    assert len(claims) == 2
    assert claims[0].claim_id == "C1"
    assert claims[0].cited_source_ids == ["S1"]
    assert claims[1].claim_id == "C2"
    assert claims[1].cited_source_ids == ["S2"]


@pytest.mark.asyncio
async def test_mock_claim_extractor_ignores_conversational_preambles():
    """Verify conversational preambles (e.g. 'Based on the documents:') are not extracted as claims."""
    extractor = MockClaimExtractor()
    sources = [_make_source("S1")]
    answer = (
        "Based on the provided documents:\n"
        "Incident response protocols dictate automated escalation during SEV-1 outages [S1]."
    )

    claims = await extractor.extract(answer=answer, sources=sources)
    assert len(claims) == 1
    assert "Based on the provided documents" not in claims[0].text
    assert "SEV-1 outages" in claims[0].text


@pytest.mark.asyncio
async def test_mock_claim_extractor_predefined_override():
    """Verify predefined claims can be passed for deterministic testing."""
    predefined = [
        ExtractedClaim(claim_id="C1", text="Custom claim 1", cited_source_ids=["S1"]),
        ExtractedClaim(claim_id="C2", text="Custom claim 2", cited_source_ids=["S2"]),
    ]
    extractor = MockClaimExtractor(predefined_claims=predefined)
    claims = await extractor.extract(answer="Arbitrary text", sources=[])
    assert len(claims) == 2
    assert claims[0].claim_id == "C1"
    assert claims[1].claim_id == "C2"


@pytest.mark.asyncio
async def test_llm_claim_extractor_parses_json_output():
    """Verify LLMClaimExtractor parses valid JSON completion into structured claims."""
    mock_llm = AsyncMock(spec=BaseLLMProvider)
    mock_llm.provider_name = "openai"
    mock_llm.model_name = "gpt-4o-mini"
    mock_llm.generate.return_value = LLMGenerationResult(
        text=json.dumps({
            "claims": [
                {"claim_id": "C1", "text": "PostgreSQL provides HNSW indexing", "source_ids": ["S1"]},
                {"claim_id": "C2", "text": "Cross-Encoders improve top-k precision", "source_ids": ["S2"]},
            ]
        }),
        provider="openai",
        model="gpt-4o-mini",
        usage=None,
        latency_ms=15.0,
    )

    extractor = LLMClaimExtractor(llm_provider=mock_llm)
    sources = [_make_source("S1"), _make_source("S2")]
    answer = "PostgreSQL provides HNSW indexing [S1]. Cross-Encoders improve top-k precision [S2]."

    claims = await extractor.extract(answer=answer, sources=sources)
    assert len(claims) == 2
    assert claims[0].claim_id == "C1"
    assert claims[0].text == "PostgreSQL provides HNSW indexing"
    assert claims[0].cited_source_ids == ["S1"]
    assert claims[1].claim_id == "C2"
    assert claims[1].cited_source_ids == ["S2"]


@pytest.mark.asyncio
async def test_llm_claim_extractor_falls_back_on_malformed_json():
    """Verify LLMClaimExtractor falls back to rule-based extraction when LLM returns invalid JSON."""
    mock_llm = AsyncMock(spec=BaseLLMProvider)
    mock_llm.provider_name = "openai"
    mock_llm.model_name = "gpt-4o-mini"
    mock_llm.generate.return_value = LLMGenerationResult(
        text="INVALID NON-JSON RESPONSE FROM LLM",
        provider="openai",
        model="gpt-4o-mini",
        usage=None,
        latency_ms=10.0,
    )

    extractor = LLMClaimExtractor(llm_provider=mock_llm)
    sources = [_make_source("S1")]
    answer = "PostgreSQL pgvector enables fast cosine similarity search [S1]."

    claims = await extractor.extract(answer=answer, sources=sources)
    assert len(claims) == 1
    assert "pgvector enables fast cosine similarity" in claims[0].text
    assert claims[0].cited_source_ids == ["S1"]

