"""Information retrieval ranking and recall metrics: Recall@K, Precision@K, HitRate@K, MRR, NDCG@K."""

import math
from typing import Dict, List, Optional, Set, Union


def recall_at_k(
    retrieved_ids: List[str],
    relevant_ids: Union[List[str], Set[str]],
    k: int,
) -> float:
    """
    Calculate Recall@K: proportion of relevant items retrieved in top K.
    
    Formula:
        Recall@K = |retrieved[:k] ∩ relevant| / |relevant|
    """
    if not relevant_ids or k <= 0:
        return 0.0

    relevant_set = set(relevant_ids)
    top_k_retrieved = set(retrieved_ids[:k])
    hits = len(top_k_retrieved.intersection(relevant_set))
    return round(hits / len(relevant_set), 4)


def precision_at_k(
    retrieved_ids: List[str],
    relevant_ids: Union[List[str], Set[str]],
    k: int,
) -> float:
    """
    Calculate Precision@K: proportion of top K retrieved items that are relevant.
    
    Formula:
        Precision@K = |retrieved[:k] ∩ relevant| / k
    """
    if k <= 0:
        return 0.0

    if not retrieved_ids:
        return 0.0

    relevant_set = set(relevant_ids)
    top_k_retrieved = set(retrieved_ids[:k])
    hits = len(top_k_retrieved.intersection(relevant_set))
    return round(hits / k, 4)


def hit_rate_at_k(
    retrieved_ids: List[str],
    relevant_ids: Union[List[str], Set[str]],
    k: int,
) -> float:
    """
    Calculate Hit Rate@K (Hit@K ∈ {0.0, 1.0}): whether at least one relevant item is in top K.
    """
    if not relevant_ids or k <= 0 or not retrieved_ids:
        return 0.0

    relevant_set = set(relevant_ids)
    top_k_retrieved = set(retrieved_ids[:k])
    return 1.0 if len(top_k_retrieved.intersection(relevant_set)) > 0 else 0.0


def reciprocal_rank(
    retrieved_ids: List[str],
    relevant_ids: Union[List[str], Set[str]],
) -> float:
    """
    Calculate Reciprocal Rank (RR): reciprocal of the 1-based rank position of the first relevant result.
    
    Formula:
        RR = 1 / (rank_first_hit)
    Returns 0.0 if no relevant items are found.
    """
    if not relevant_ids or not retrieved_ids:
        return 0.0

    relevant_set = set(relevant_ids)
    for rank_idx, item_id in enumerate(retrieved_ids, start=1):
        if item_id in relevant_set:
            return round(1.0 / rank_idx, 4)

    return 0.0


def ndcg_at_k(
    retrieved_ids: List[str],
    relevance_map: Dict[str, float],
    k: int,
) -> float:
    """
    Calculate Normalized Discounted Cumulative Gain at K (NDCG@K).
    
    Supports graded relevance levels (e.g. 0=irrelevant, 1=partial, 2=high) or binary relevance.
    Formula:
        DCG@K = sum_{i=1}^K (2^{rel_i} - 1) / log2(i + 1)
        IDCG@K = ideal DCG obtained by sorting all relevance scores descending
        NDCG@K = DCG@K / IDCG@K
    """
    if k <= 0 or not retrieved_ids or not relevance_map:
        return 0.0

    # Calculate actual DCG
    dcg = 0.0
    for idx, item_id in enumerate(retrieved_ids[:k], start=1):
        rel = float(relevance_map.get(item_id, 0.0))
        if rel > 0.0:
            dcg += (math.pow(2, rel) - 1.0) / math.log2(idx + 1.0)

    # Calculate Ideal DCG (IDCG)
    ideal_scores = sorted(relevance_map.values(), reverse=True)[:k]
    idcg = 0.0
    for idx, rel in enumerate(ideal_scores, start=1):
        if rel > 0.0:
            idcg += (math.pow(2, rel) - 1.0) / math.log2(idx + 1.0)

    if idcg == 0.0:
        return 0.0

    return round(dcg / idcg, 4)

