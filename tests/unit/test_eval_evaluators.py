"""Unit tests for DeterministicEvaluator and LLM-as-a-judge evaluators."""

import json
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock
import uuid
import pytest
from app.evaluation.evaluators.deterministic import DeterministicEvaluator
from app.evaluation.evaluators.llm_judge import LLMJudge, MockLLMJudge
from app.evaluation.schemas import CaseType, EvaluationCase
from app.schemas.rag import SourceMetadata
from app.schemas.verification import OverallVerificationStatus, VerificationResult, VerificationSummary
from app.services.generation.base import BaseLLMProvider, LLMGenerationResult


def _make_source(source_id: str, content: str, doc_id: Optional[uuid.UUID] = None) -> SourceMetadata:
    return SourceMetadata(
        source_id=source_id,
        chunk_id=uuid.uuid4(),
        document_id=doc_id or uuid.uuid4(),
        document_filename="test_doc.pdf",
        content=content,
        page_number=1,
        chunk_index=0,
        token_count=15,
        rerank_score=2.0,
    )


def test_deterministic_evaluator_evaluates_case():
    """Verify DeterministicEvaluator calculates retrieval, context, and answer metrics."""
    evaluator = DeterministicEvaluator()
    doc_id = uuid.uuid4()
    src = _make_source("S1", "PostgreSQL 16 supports HNSW vector indexing.", doc_id)

    case = EvaluationCase(
        case_id="rag-test-1",
        case_type=CaseType.FACTUAL,
        question="How does PostgreSQL handle vector indexing?",
        expected_answer="HNSW",
        reference_answer="PostgreSQL supports HNSW vector indexing.",
        relevant_keywords=["HNSW", "PostgreSQL"],
        relevant_document_ids=[str(doc_id)],
    )

    metrics = evaluator.evaluate_case(
        case=case,
        retrieved_sources=[src],
        generated_answer="PostgreSQL supports HNSW.",
        verification=None,
    )

    assert metrics["recall@1"] == 1.0
    assert metrics["hit_rate@1"] == 1.0
    assert metrics["mrr"] == 1.0
    assert metrics["exact_match"] == 1.0
    assert metrics["lexical_similarity"] is not None
    assert metrics["context_relevance_lexical"] is not None


@pytest.mark.asyncio
async def test_mock_llm_judge():
    """Verify MockLLMJudge returns deterministic configured scores."""
    judge = MockLLMJudge(fixed_score=0.92, fixed_reason="High precision response")
    res = await judge.evaluate_answer(
        question="What is HNSW?",
        generated_answer="HNSW is a graph index.",
        retrieved_sources=[],
    )
    assert res.score == 0.92
    assert res.reason == "High precision response"


@pytest.mark.asyncio
async def test_llm_judge_parses_json_and_enforces_bounds():
    """Verify LLMJudge parses JSON output and bounds score between 0.0 and 1.0."""
    mock_llm = AsyncMock(spec=BaseLLMProvider)
    mock_llm.provider_name = "openai"
    mock_llm.model_name = "gpt-4o-mini"
    mock_llm.generate.return_value = LLMGenerationResult(
        text=json.dumps({"score": 1.25, "reason": "Score will be clipped to 1.0"}),
        provider="openai",
        model="gpt-4o-mini",
        usage=None,
        latency_ms=10.0,
    )

    judge = LLMJudge(llm_provider=mock_llm)
    res = await judge.evaluate_answer(
        question="What is HNSW?",
        generated_answer="HNSW is an approximate nearest neighbor graph.",
        retrieved_sources=[_make_source("S1", "HNSW graph content")],
    )

    assert res.score == 1.0  # Clipped from 1.25
    assert "Score will be clipped" in res.reason


@pytest.mark.asyncio
async def test_llm_judge_falls_back_on_error():
    """Verify LLMJudge falls back to mock judge if model returns invalid JSON."""
    mock_llm = AsyncMock(spec=BaseLLMProvider)
    mock_llm.provider_name = "openai"
    mock_llm.model_name = "gpt-4o-mini"
    mock_llm.generate.return_value = LLMGenerationResult(
        text="MALFORMED_NON_JSON_OUTPUT",
        provider="openai",
        model="gpt-4o-mini",
        usage=None,
        latency_ms=5.0,
    )

    judge = LLMJudge(llm_provider=mock_llm)
    res = await judge.evaluate_answer(
        question="Query",
        generated_answer="Answer",
        retrieved_sources=[],
    )

    assert res.score >= 0.0
    assert "Mock evaluation" in res.reason
