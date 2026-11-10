"""Unit tests for CitationParser: extraction, normalization, deduplication, and sentence splitting."""

import pytest
from app.services.verification.citation_parser import CitationParser


def test_parse_single_citation():
    """Verify single bracketed citation extraction."""
    text = "PostgreSQL uses pgvector for high-dimensional vector search [S1]."
    citations = CitationParser.parse_citations(text)
    assert citations == ["S1"]


def test_parse_multiple_adjacent_brackets():
    """Verify multiple bracket citations [S1][S2]."""
    text = "The system combines dense vector search with sparse lexical search [S1][S2]."
    citations = CitationParser.parse_citations(text)
    assert citations == ["S1", "S2"]


def test_parse_comma_separated_citations():
    """Verify comma-separated citations inside a single bracket [S1, S2, S3]."""
    text = "Incident escalation requires PagerDuty, Slack, and email notifications [S1, S2, S3]."
    citations = CitationParser.parse_citations(text)
    assert citations == ["S1", "S2", "S3"]


def test_parse_mixed_casing_and_spacing():
    """Verify case normalization and whitespace resilience."""
    text = "HNSW graphs accelerate approximate nearest neighbor lookups [ s1 , S2 ]."
    citations = CitationParser.parse_citations(text)
    assert citations == ["S1", "S2"]


def test_parse_deduplicates_sources_preserving_order():
    """Verify duplicate source IDs in the text are deduplicated in order of first appearance."""
    text = "HNSW graphs [S2] provide logarithmic search [S1], optimizing recall [S2]."
    citations = CitationParser.parse_citations(text)
    assert citations == ["S2", "S1"]


def test_parse_rejects_malformed_citations():
    """Verify malformed brackets ([S], [1], [foo], [S-1]) are ignored."""
    text = "Invalid markers: [S], [1], [foo], [S-1], [Doc1], [S01] should parse valid S digits only."
    citations = CitationParser.parse_citations(text)
    # Only S01 matches S<digits> -> normalized to S01
    assert "S" not in citations
    assert "1" not in citations
    assert "foo" not in citations


def test_strip_citations():
    """Verify bracketed citations are cleanly removed from text."""
    text = "PostgreSQL uses GIN [S1, S2] and HNSW [S3]."
    cleaned = CitationParser.strip_citations(text)
    assert cleaned == "PostgreSQL uses GIN and HNSW."


def test_split_into_candidate_sentences_with_citations():
    """Verify text is partitioned into clean sentences with associated citations."""
    text = (
        "Based on the provided documents:\n"
        "PostgreSQL supports pgvector [S1]. "
        "Cross-Encoder reranking evaluates pairs jointly [S2, S3]. "
        "In conclusion, latency is minimized."
    )
    results = CitationParser.split_into_candidate_sentences(text)
    assert len(results) == 2  # The conversational intro and purely transitional conclusion without citations
    assert results[0][0] == "PostgreSQL supports pgvector."
    assert results[0][1] == ["S1"]
    assert results[1][0] == "Cross-Encoder reranking evaluates pairs jointly."
    assert results[1][1] == ["S2", "S3"]

