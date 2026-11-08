"""Base parser abstractions and data structures."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ExtractedPage(BaseModel):
    """Represents text and metadata extracted from an individual page."""

    page_number: Optional[int] = Field(
        default=None,
        description="1-indexed physical page number (None for unpaged formats like DOCX/TXT)",
    )
    text: str = Field(description="Extracted raw text content of the page")
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Page-level metadata (e.g. dimensions, rotation, word count)",
    )


class ParsedDocument(BaseModel):
    """Normalized document representation produced by all format parsers."""

    filename: str
    file_type: str
    total_pages: int = Field(default=1, description="Total physical or logical pages")
    pages: List[ExtractedPage] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Document-level metadata (author, title, creation_date, etc.)",
    )

    @property
    def full_text(self) -> str:
        """Concatenated text of all pages separated by double newlines."""
        return "\n\n".join(p.text for p in self.pages if p.text.strip())


class BaseParser(ABC):
    """Abstract base class for document format parsers."""

    @abstractmethod
    def parse(self, file_bytes: bytes, filename: str) -> ParsedDocument:
        """Parse raw file bytes into a structured ParsedDocument."""
        pass

