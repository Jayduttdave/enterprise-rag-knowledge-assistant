"""Citation and source reference parser for extracted answer texts."""

import re
from typing import List, Set, Tuple


class CitationParser:
    """
    Parses, validates, and normalizes source citation markers in generated text.
    
    Supports canonical notation from Phase 8:
    - Single citations: '[S1]'
    - Multiple bracket citations: '[S1][S2]'
    - Comma-separated citations: '[S1, S2]' or '[S1, S2, S3]'
    - Mixed spacing: '[ S1 , S2 ]'
    
    Rejects malformed citations such as '[S]', '[1]', '[S-1]', or '[Doc1]'.
    """

    # Matches bracket groups containing one or more S<digits> tokens separated by commas
    BRACKET_GROUP_PATTERN = re.compile(r"\[\s*([Ss]\d+(?:\s*,\s*[Ss]\d+)*)\s*\]")
    # Matches individual S<digits> tokens
    SINGLE_SOURCE_PATTERN = re.compile(r"[Ss](\d+)")

    @classmethod
    def parse_citations(cls, text: str) -> List[str]:
        """
        Extract and return a deduplicated, order-preserved list of normalized source IDs.
        
        Example:
            'PostgreSQL uses GIN [S1, S2] and HNSW [S1].' -> ['S1', 'S2']
        """
        if not text or not isinstance(text, str):
            return []

        found_ids: List[str] = []
        seen: Set[str] = set()

        for match in cls.BRACKET_GROUP_PATTERN.finditer(text):
            group_content = match.group(1)
            for single in cls.SINGLE_SOURCE_PATTERN.finditer(group_content):
                num_str = single.group(1)
                normalized_id = f"S{num_str}"
                if normalized_id not in seen:
                    seen.add(normalized_id)
                    found_ids.append(normalized_id)

        return found_ids

    @classmethod
    def strip_citations(cls, text: str) -> str:
        """
        Remove citation brackets from text to obtain clean assertion content.
        
        Example:
            'PostgreSQL uses GIN [S1].' -> 'PostgreSQL uses GIN.'
        """
        if not text:
            return ""
        cleaned = cls.BRACKET_GROUP_PATTERN.sub("", text)
        # Fix spacing before punctuation (e.g. 'HNSW .' -> 'HNSW.')
        cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
        # Normalize multiple spaces created by stripping
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
        return cleaned.strip()

    @classmethod
    def split_into_candidate_sentences(cls, text: str) -> List[Tuple[str, List[str]]]:
        """
        Split a generated answer into sentence segments while preserving their associated citations.
        
        Filters out purely transitional phrases (e.g. 'Based on the provided documents:').
        Returns list of (clean_sentence_text, list_of_cited_source_ids).
        """
        if not text or not text.strip():
            return []

        # Split on sentence terminals (. ! ?) followed by whitespace or line breaks
        raw_segments = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
        results: List[Tuple[str, List[str]]] = []

        transitional_prefixes = (
            "based on the provided documents",
            "based on the retrieved documents",
            "according to the provided documents",
            "based on the documentation",
            "according to the documentation",
            "in the provided documents",
            "based on the retrieved context",
            "here is what the documents state",
            "in conclusion",
            "to summarize",
        )

        for segment in raw_segments:
            seg_stripped = segment.strip()
            if not seg_stripped:
                continue

            citations = cls.parse_citations(seg_stripped)
            clean_text = cls.strip_citations(seg_stripped)

            lower_clean = clean_text.lower().rstrip(":")
            if any(lower_clean.startswith(prefix) for prefix in transitional_prefixes) and (not citations or len(clean_text) < 50):
                # If segment is purely a transitional header/conclusion without citations, skip standalone extraction
                continue

            if clean_text:
                results.append((clean_text, citations))

        return results
