"""Unit tests for embedding providers (Sentence Transformers and Mock)."""

import math
import pytest
from app.core.errors import EmbeddingError
from app.services.embeddings.factory import (
    get_embedding_provider,
    reset_embedding_provider,
    set_embedding_provider,
)
from app.services.embeddings.mock import MockEmbeddingProvider
from app.services.embeddings.sentence_transformer import SentenceTransformerEmbeddingProvider


@pytest.mark.asyncio
async def test_sentence_transformer_provider_init_and_dimension():
    """Verify SentenceTransformer provider initializes and discovers 384 dimensions."""
    provider = SentenceTransformerEmbeddingProvider(
        model_name="all-MiniLM-L6-v2",
        expected_dimension=384,
        batch_size=16,
    )
    assert provider.provider_name == "sentence-transformers"
    assert provider.model_name == "all-MiniLM-L6-v2"
    assert provider.dimension == 384


@pytest.mark.asyncio
async def test_sentence_transformer_dimension_mismatch_raises_error():
    """Verify provider raises EmbeddingError when configured dimension disagrees with model."""
    with pytest.raises(EmbeddingError) as exc_info:
        SentenceTransformerEmbeddingProvider(
            model_name="all-MiniLM-L6-v2",
            expected_dimension=768,  # Intentionally incorrect (model produces 384)
        )
    assert "dimension mismatch" in str(exc_info.value.message).lower()


@pytest.mark.asyncio
async def test_sentence_transformer_embed_query_unit_norm():
    """Verify single query embedding is L2 unit-normalized and has 384 dimensions."""
    provider = SentenceTransformerEmbeddingProvider(model_name="all-MiniLM-L6-v2")
    vector = await provider.embed_query("Enterprise search query")

    assert isinstance(vector, list)
    assert len(vector) == 384
    assert all(isinstance(x, float) for x in vector)

    # Calculate L2 norm: sqrt(sum(x^2)) ≈ 1.0
    l2_norm = math.sqrt(sum(x * x for x in vector))
    assert abs(l2_norm - 1.0) < 1e-4


@pytest.mark.asyncio
async def test_sentence_transformer_batch_embedding_order_and_count():
    """Verify batch embedding preserves count and exact ordering across batch partitions."""
    provider = SentenceTransformerEmbeddingProvider(
        model_name="all-MiniLM-L6-v2",
        batch_size=2,  # Small batch to force multiple batch iterations
    )
    texts = [
        "First document paragraph about security controls.",
        "Second document paragraph detailing PTO policies.",
        "Third document paragraph explaining database clustering.",
        "Fourth document paragraph on container orchestration.",
        "Fifth trailing single paragraph.",
    ]

    embeddings = await provider.embed_texts(texts)

    assert len(embeddings) == len(texts)
    for emb in embeddings:
        assert len(emb) == 384
        l2_norm = math.sqrt(sum(x * x for x in emb))
        assert abs(l2_norm - 1.0) < 1e-4

    # Verify deterministic ordering: individual query embedding should match batch item
    single_third = await provider.embed_query(texts[2])
    for val_batch, val_single in zip(embeddings[2], single_third):
        assert abs(val_batch - val_single) < 1e-4


@pytest.mark.asyncio
async def test_sentence_transformer_empty_input():
    """Verify empty input list returns empty list without error."""
    provider = SentenceTransformerEmbeddingProvider(model_name="all-MiniLM-L6-v2")
    result = await provider.embed_texts([])
    assert result == []


@pytest.mark.asyncio
async def test_sentence_transformer_empty_query_raises():
    """Verify empty query string raises EmbeddingError."""
    provider = SentenceTransformerEmbeddingProvider(model_name="all-MiniLM-L6-v2")
    with pytest.raises(EmbeddingError):
        await provider.embed_query("   ")


@pytest.mark.asyncio
async def test_mock_embedding_provider_deterministic():
    """Verify MockEmbeddingProvider generates reproducible unit-norm vectors."""
    mock_provider = MockEmbeddingProvider(dimension=384, model_name="mock-384")
    assert mock_provider.dimension == 384

    v1 = await mock_provider.embed_query("Policy statement A")
    v2 = await mock_provider.embed_query("Policy statement A")
    v3 = await mock_provider.embed_query("Policy statement B")

    assert v1 == v2
    assert v1 != v3
    assert len(v1) == 384

    l2_norm = math.sqrt(sum(x * x for x in v1))
    assert abs(l2_norm - 1.0) < 1e-3


def test_embedding_factory_singleton_and_reset():
    """Verify factory returns cached singleton and allows test resets."""
    reset_embedding_provider()

    p1 = get_embedding_provider()
    p2 = get_embedding_provider()
    assert p1 is p2

    mock = MockEmbeddingProvider()
    set_embedding_provider(mock)
    assert get_embedding_provider() is mock

    reset_embedding_provider()

