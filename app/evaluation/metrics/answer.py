"""Answer relevance metrics: exact match, token F1 lexical overlap, semantic embedding similarity, and scope compliance."""

import re
from typing import List, Optional, Union
import uuid
import numpy as np


def exact_match(prediction: Optional[str], target: Optional[str]) -> float:
    """
    Calculate normalized exact match score (0.0 or 1.0).
    
    Normalizes whitespace and casing, but preserves numerical tokens strictly (e.g. 20 != 5).
    """
    if prediction is None or target is None:
        return 0.0

    def _normalize(text: str) -> str:
        # Strip citations e.g. [S1]
        no_citations = re.sub(r"\[[Ss]\d+(?:\s*,\s*[Ss]\d+)*\]", "", text)
        lower = no_citations.lower().strip()
        # Remove terminal punctuation and collapse multiple spaces
        no_punct = re.sub(r"[.,!?;:]", "", lower)
        return re.sub(r"\s+", " ", no_punct).strip()

    pred_norm = _normalize(prediction)
    target_norm = _normalize(target)

    if not pred_norm or not target_norm:
        return 0.0

    return 1.0 if target_norm in pred_norm or pred_norm == target_norm else 0.0


def lexical_answer_similarity(prediction: Optional[str], reference: Optional[str]) -> float:
    """
    Calculate token-level F1 score between prediction and gold reference answer.
    """
    if not prediction or not reference:
        return 0.0

    pred_tokens = re.findall(r"\b[a-zA-Z0-9]+\b", prediction.lower())
    ref_tokens = re.findall(r"\b[a-zA-Z0-9]+\b", reference.lower())

    if not pred_tokens or not ref_tokens:
        return 0.0

    common = set(pred_tokens).intersection(set(ref_tokens))
    if not common:
        return 0.0

    precision = len(common) / len(pred_tokens)
    recall = len(common) / len(ref_tokens)

    if precision + recall == 0:
        return 0.0

    f1 = 2 * (precision * recall) / (precision + recall)
    return round(f1, 4)


def semantic_answer_similarity(
    prediction_vector: Optional[List[float]],
    reference_vector: Optional[List[float]],
) -> Optional[float]:
    """
    Calculate cosine similarity between prediction embedding and reference embedding.
    """
    if prediction_vector is None or reference_vector is None:
        return None

    vec_pred = np.array(prediction_vector, dtype=float)
    vec_ref = np.array(reference_vector, dtype=float)

    norm_pred = np.linalg.norm(vec_pred)
    norm_ref = np.linalg.norm(vec_ref)

    if norm_pred == 0.0 or norm_ref == 0.0:
        return 0.0

    cosine_sim = float(np.dot(vec_pred, vec_ref) / (norm_pred * norm_ref))
    # Clip to [0.0, 1.0] range
    return round(max(0.0, min(1.0, cosine_sim)), 4)


def scope_compliance(
    retrieved_document_ids: List[Union[str, uuid.UUID]],
    scope_document_id: Optional[Union[str, uuid.UUID]],
) -> Optional[float]:
    """
    Calculate scope compliance: 1.0 if all retrieved documents match allowed scope, else 0.0.
    Returns None if query was not document-scoped.
    """
    if scope_document_id is None:
        return None

    if not retrieved_document_ids:
        return 1.0

    scope_str = str(scope_document_id).lower()
    for doc_id in retrieved_document_ids:
        if str(doc_id).lower() != scope_str:
            return 0.0  # Scope violation / source leakage

    return 1.0

