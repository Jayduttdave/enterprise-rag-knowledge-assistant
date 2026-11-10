"""Source identifier validation and mapping against authentic retrieved evidence."""

from typing import Dict, List, Optional, Set, Tuple
from app.schemas.rag import SourceMetadata


class SourceValidator:
    """
    Validates cited source identifiers against the authentic retrieved candidate set.
    
    Ensures that references like '[S1]' correspond to legitimate retrieved chunks,
    and identifies hallucinated or malformed source references (e.g., '[S99]').
    """

    def __init__(self, retrieved_sources: List[SourceMetadata]):
        """Initialize validator with the authoritative retrieved source set."""
        self._sources_by_id: Dict[str, SourceMetadata] = {
            src.source_id.upper(): src for src in retrieved_sources
        }

    @property
    def available_source_ids(self) -> Set[str]:
        """Set of authentic source identifiers retrieved for the query."""
        return set(self._sources_by_id.keys())

    def is_valid_source(self, source_id: str) -> bool:
        """Check whether a specific source identifier exists in the retrieved set."""
        if not source_id or not isinstance(source_id, str):
            return False
        return source_id.upper() in self._sources_by_id

    def get_source(self, source_id: str) -> Optional[SourceMetadata]:
        """Retrieve the SourceMetadata object for a valid source identifier."""
        if not source_id:
            return None
        return self._sources_by_id.get(source_id.upper())

    def validate_citations(
        self,
        cited_source_ids: List[str],
    ) -> Tuple[List[str], List[str]]:
        """
        Partition a list of cited source IDs into valid and invalid sets.
        
        Returns:
            Tuple of (valid_source_ids, invalid_source_ids), preserving order without duplicates.
        """
        valid_ids: List[str] = []
        invalid_ids: List[str] = []
        seen_valid: Set[str] = set()
        seen_invalid: Set[str] = set()

        for sid in cited_source_ids:
            normalized = sid.upper()
            if self.is_valid_source(normalized):
                if normalized not in seen_valid:
                    seen_valid.add(normalized)
                    valid_ids.append(normalized)
            else:
                if normalized not in seen_invalid:
                    seen_invalid.add(normalized)
                    invalid_ids.append(normalized)

        return valid_ids, invalid_ids

    def get_valid_source_map(self) -> Dict[str, SourceMetadata]:
        """Return a copy of the valid source ID to SourceMetadata mapping."""
        return dict(self._sources_by_id)

