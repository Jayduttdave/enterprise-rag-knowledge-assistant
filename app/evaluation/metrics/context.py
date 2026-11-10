"""Context relevance evaluators measuring keyword and token alignment between query and retrieved chunks."""

import re
from typing import List


def context_relevance_lexical(
    question: str,
    retrieved_chunk_contents: List[str],
    stop_words: set = None,
) -> float:
    """
    Calculate lexical context relevance based on substantive keyword overlap.
    
    Formula:
        context_relevance_lexical = |query_keywords ∩ context_keywords| / |query_keywords|
    """
    if not question or not retrieved_chunk_contents:
        return 0.0

    if stop_words is None:
        stop_words = {
            "what", "is", "the", "how", "why", "does", "do", "used", "for", "in",
            "and", "a", "an", "of", "to", "with", "from", "on", "are", "can",
        }

    q_tokens = set(re.findall(r"\b[a-zA-Z0-9_-]{3,}\b", question.lower()))
    substantive_q = q_tokens - stop_words

    if not substantive_q:
        return 0.5  # Neutral when query contains only stop words

    all_context_text = " ".join(retrieved_chunk_contents).lower()
    context_tokens = set(re.findall(r"\b[a-zA-Z0-9_-]{3,}\b", all_context_text))

    overlap = substantive_q.intersection(context_tokens)
    return round(len(overlap) / len(substantive_q), 4)

