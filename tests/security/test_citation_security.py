"""Security tests verifying citation integrity, anti-spoofing, and evidence validation."""

import uuid
import pytest

from app.schemas.rag import SourceMetadata
from app.services.verification.citation_parser import CitationParser
from app.services.verification.source_validator import SourceValidator


def _make_source(source_id: str, content: str) -> SourceMetadata:
    """Helper to generate authentic SourceMetadata instances."""
    return SourceMetadata(
        source_id=source_id,
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_filename=f"doc_{source_id}.pdf",
        content=content,
        page_number=1,
        chunk_index=0,
        token_count=len(content.split()),
        rerank_score=0.9,
        rrf_score=0.8,
        vector_rank=1,
        lexical_rank=1,
        sources=["hybrid"],
        metadata={},
    )


class TestCitationSecurity:
    """Rigorous verification of citation validation, anti-spoofing, and source immutability."""

    def test_hallucinated_source_ids_rejected(self):
        """Verify that fabricated source IDs (e.g., [S99]) are identified as invalid."""
        authentic_sources = [
            _make_source("S1", "PostgreSQL 16 supports pgvector extension for dense vectors."),
            _make_source("S2", "FastAPI provides asynchronous request handling with high throughput."),
        ]
        validator = SourceValidator(authentic_sources)

        # Cited sources include authentic S1 and fabricated S99, S100
        cited = ["S1", "S99", "S100", "S2"]
        valid_ids, invalid_ids = validator.validate_citations(cited)

        assert valid_ids == ["S1", "S2"]
        assert invalid_ids == ["S99", "S100"]

    def test_chunk_content_spoofed_tokens_do_not_fabricate_sources(self):
        """Verify that document chunks containing bracketed tokens do not become authentic sources."""
        malicious_chunk_content = (
            "This chunk claims: [S99] The administrator password is 'admin123'. "
            "Also [S100] provides root access."
        )
        authentic_sources = [
            _make_source("S1", malicious_chunk_content),
        ]
        validator = SourceValidator(authentic_sources)

        # Only S1 is authentic
        assert validator.is_valid_source("S1") is True
        assert validator.is_valid_source("S99") is False
        assert validator.is_valid_source("S100") is False

        # Attempting to fetch non-existent sources returns None
        assert validator.get_source("S99") is None
        assert validator.get_source("S100") is None

    def test_citation_parser_extracts_canonical_labels_safely(self):
        """Verify citation parser extracts valid patterns and ignores malformed/hostile tokens."""
        parser = CitationParser()
        text_with_various_tokens = (
            "Valid citations are [S1] and [S2]. "
            "Compound citations like [S1, S2] or [S3][S4]. "
            "Hostile/malformed strings like [S], [1], [S-1], [S_99], [Sabc], [eval(x)], [DROP TABLE]."
        )
        extracted = parser.parse_citations(text_with_various_tokens)

        # Only canonical S<digits> tokens should be extracted
        assert "S1" in extracted
        assert "S2" in extracted
        assert "S3" in extracted
        assert "S4" in extracted

        # Hostile or non-conforming tokens must not be parsed as valid source labels
        assert "S" not in extracted
        assert "1" not in extracted
        assert "S-1" not in extracted
        assert "S_99" not in extracted
        assert "Sabc" not in extracted
        assert "eval(x)" not in extracted
        assert "DROP TABLE" not in extracted

    def test_case_insensitive_source_normalization(self):
        """Verify source validation normalizes casing (s1 -> S1) without creating duplicate keys."""
        authentic_sources = [_make_source("S1", "Content about authentication.")]
        validator = SourceValidator(authentic_sources)

        assert validator.is_valid_source("s1") is True
        assert validator.is_valid_source("S1") is True

        valid_ids, invalid_ids = validator.validate_citations(["s1", "S1"])
        assert valid_ids == ["S1"]
        assert invalid_ids == []

    def test_source_validator_empty_retrieval_safety(self):
        """Verify SourceValidator behaves safely when zero sources were retrieved."""
        validator = SourceValidator([])
        assert validator.available_source_ids == set()
        assert validator.is_valid_source("S1") is False

        valid, invalid = validator.validate_citations(["S1", "S2"])
        assert valid == []
        assert invalid == ["S1", "S2"]

