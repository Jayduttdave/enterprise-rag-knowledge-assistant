"""Unit tests for SourceValidator: checking valid, invalid, duplicate, and empty source sets."""

import uuid
import pytest
from app.schemas.rag import SourceMetadata
from app.services.verification.source_validator import SourceValidator


def _make_source(source_id: str, content: str = "Test content") -> SourceMetadata:
    return SourceMetadata(
        source_id=source_id,
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_filename="test_doc.pdf",
        content=content,
        page_number=1,
        chunk_index=0,
        token_count=10,
        rerank_score=1.5,
        rrf_score=0.03,
    )


def test_valid_sources_identified():
    """Verify known source IDs are recognized as valid."""
    sources = [_make_source("S1"), _make_source("S2")]
    validator = SourceValidator(retrieved_sources=sources)

    assert validator.is_valid_source("S1") is True
    assert validator.is_valid_source("s1") is True  # Case insensitive
    assert validator.is_valid_source("S2") is True
    assert validator.available_source_ids == {"S1", "S2"}


def test_invalid_sources_rejected():
    """Verify uncited or nonexistent source IDs are rejected (e.g. S99, S999)."""
    sources = [_make_source("S1"), _make_source("S2")]
    validator = SourceValidator(retrieved_sources=sources)

    assert validator.is_valid_source("S3") is False
    assert validator.is_valid_source("S99") is False
    assert validator.is_valid_source("S999") is False
    assert validator.is_valid_source("") is False
    assert validator.is_valid_source("INVALID") is False


def test_validate_citations_partitions_correctly():
    """Verify cited IDs are correctly partitioned into valid and invalid sets."""
    sources = [_make_source("S1"), _make_source("S2")]
    validator = SourceValidator(retrieved_sources=sources)

    cited = ["S1", "S99", "S2", "S999", "S1"]  # Contains duplicates and invalid IDs
    valid_ids, invalid_ids = validator.validate_citations(cited)

    assert valid_ids == ["S1", "S2"]
    assert invalid_ids == ["S99", "S999"]


def test_empty_retrieved_sources():
    """Verify validator handles empty retrieved source set safely."""
    validator = SourceValidator(retrieved_sources=[])

    assert validator.available_source_ids == set()
    assert validator.is_valid_source("S1") is False

    valid_ids, invalid_ids = validator.validate_citations(["S1", "S2"])
    assert valid_ids == []
    assert invalid_ids == ["S1", "S2"]


def test_get_source_metadata():
    """Verify retrieval of SourceMetadata by source_id."""
    s1 = _make_source("S1", "PostgreSQL content")
    validator = SourceValidator(retrieved_sources=[s1])

    retrieved = validator.get_source("S1")
    assert retrieved is not None
    assert retrieved.content == "PostgreSQL content"
    assert validator.get_source("S99") is None

