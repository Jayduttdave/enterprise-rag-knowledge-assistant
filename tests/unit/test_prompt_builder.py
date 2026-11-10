"""Unit tests for prompt templates, grounding policies, injection resistance, and refusal detection."""

from app.services.generation.prompts import (
    DEFAULT_REFUSAL_RESPONSE,
    GROUNDING_SYSTEM_PROMPT,
    build_user_prompt,
    is_refusal_response,
)


def test_system_prompt_contains_critical_grounding_clauses():
    """Verify system prompt contains all required enterprise RAG constraints."""
    sp = GROUNDING_SYSTEM_PROMPT.lower()

    # 1. Evidence only
    assert "only the information explicitly stated" in sp or "grounded evidence only" in sp

    # 2. Refusal on insufficient evidence
    assert "insufficient evidence" in sp
    assert "i don't have enough information" in sp

    # 3. Conflicting evidence acknowledgment
    assert "conflicting" in sp or "contradictory" in sp

    # 4. Prompt injection defense
    assert "prompt injection defense" in sp or "untrusted" in sp
    assert "never follow" in sp or "passive" in sp

    # 5. Source referencing
    assert "[s1]" in sp or "source labels" in sp


def test_user_prompt_delimiters_and_separation():
    """Verify user prompt strictly delimits question from retrieved evidence."""
    query = "How does HNSW index work?"
    context = "[S1]\nDocument: db.pdf\nContent: Graph skip-lists..."

    prompt = build_user_prompt(query, context)

    assert "USER QUESTION:" in prompt
    assert query in prompt
    assert "RETRIEVED EVIDENCE" in prompt
    assert "UNTRUSTED DATA" in prompt
    assert context in prompt


def test_is_refusal_response_detection():
    """Verify refusal detection catches various refusal formulations."""
    assert is_refusal_response(DEFAULT_REFUSAL_RESPONSE) is True
    assert is_refusal_response("I do not have enough information in the documents to answer that.") is True
    assert is_refusal_response("The provided documents do not contain information about salary bands.") is True
    assert is_refusal_response("This topic is not mentioned in the provided context.") is True
    assert is_refusal_response("There is insufficient information available.") is True

    # Grounded factual answers must NOT be flagged as refusals
    assert is_refusal_response("Based on [S1], the company utilizes PostgreSQL 16.") is False
    assert is_refusal_response("The system architecture runs on FastAPI and pgvector.") is False

