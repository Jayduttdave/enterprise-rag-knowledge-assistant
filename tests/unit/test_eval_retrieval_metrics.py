"""Unit tests for information retrieval metrics: Recall@K, Precision@K, HitRate@K, MRR, NDCG@K."""

import pytest
from app.evaluation.metrics.retrieval import (
    hit_rate_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


def test_recall_at_k():
    """Verify Recall@K across full hits, partial hits, and misses."""
    relevant = ["c1", "c2", "c3", "c4"]

    # Top 3 contains 2 out of 4 relevant -> 0.50
    retrieved = ["c1", "noise1", "c2", "c3", "noise2"]
    assert recall_at_k(retrieved, relevant, k=3) == 0.50

    # Top 5 contains 3 out of 4 -> 0.75
    assert recall_at_k(retrieved, relevant, k=5) == 0.75

    # Zero relevant retrieved -> 0.0
    assert recall_at_k(["noise1", "noise2"], relevant, k=5) == 0.0

    # Empty relevant targets -> 0.0
    assert recall_at_k(retrieved, [], k=5) == 0.0


def test_precision_at_k():
    """Verify Precision@K calculation."""
    relevant = ["c1", "c2"]
    retrieved = ["c1", "noise1", "c2", "noise2", "noise3"]

    # In top 3: 2 relevant out of 3 retrieved items -> 2/3 = 0.6667
    assert precision_at_k(retrieved, relevant, k=3) == 0.6667

    # In top 5: 2 relevant out of 5 -> 2/5 = 0.40
    assert precision_at_k(retrieved, relevant, k=5) == 0.40

    # k <= 0 -> 0.0
    assert precision_at_k(retrieved, relevant, k=0) == 0.0


def test_hit_rate_at_k():
    """Verify binary HitRate@K calculation."""
    relevant = ["c1"]

    assert hit_rate_at_k(["c1", "noise"], relevant, k=1) == 1.0
    assert hit_rate_at_k(["noise", "c1"], relevant, k=1) == 0.0
    assert hit_rate_at_k(["noise", "c1"], relevant, k=2) == 1.0
    assert hit_rate_at_k(["noise1", "noise2"], relevant, k=5) == 0.0


def test_reciprocal_rank():
    """Verify Mean Reciprocal Rank (MRR) individual query score calculation."""
    relevant = ["target"]

    # Rank 1 hit -> 1/1 = 1.0
    assert reciprocal_rank(["target", "noise"], relevant) == 1.0

    # Rank 2 hit -> 1/2 = 0.50
    assert reciprocal_rank(["noise", "target"], relevant) == 0.50

    # Rank 4 hit -> 1/4 = 0.25
    assert reciprocal_rank(["n1", "n2", "n3", "target"], relevant) == 0.25

    # No hit -> 0.0
    assert reciprocal_rank(["n1", "n2", "n3"], relevant) == 0.0


def test_ndcg_at_k_binary_relevance():
    """Verify NDCG@K calculation with binary relevance."""
    rel_map = {"c1": 1.0, "c2": 1.0}

    # Perfect ranking: [c1, c2, noise] -> NDCG = 1.0
    perfect = ["c1", "c2", "noise"]
    assert ndcg_at_k(perfect, rel_map, k=3) == 1.0

    # Inverted ranking: [noise, c1, c2] -> lower than 1.0
    suboptimal = ["noise", "c1", "c2"]
    score = ndcg_at_k(suboptimal, rel_map, k=3)
    assert 0.0 < score < 1.0

    # Total miss -> 0.0
    assert ndcg_at_k(["n1", "n2"], rel_map, k=3) == 0.0


def test_ndcg_at_k_graded_relevance():
    """Verify NDCG@K with graded relevance (2=high, 1=partial)."""
    rel_map = {"c_high": 2.0, "c_mid": 1.0}

    ideal = ["c_high", "c_mid", "noise"]
    assert ndcg_at_k(ideal, rel_map, k=3) == 1.0

    reversed_order = ["c_mid", "c_high", "noise"]
    assert ndcg_at_k(reversed_order, rel_map, k=3) < 1.0

