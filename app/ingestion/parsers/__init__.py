"""Document parsers package."""

from app.ingestion.parsers.base import BaseParser, ExtractedPage, ParsedDocument
from app.ingestion.parsers.docx import DOCXParser
from app.ingestion.parsers.factory import get_parser
from app.ingestion.parsers.pdf import PDFParser
from app.ingestion.parsers.txt import TXTParser

__all__ = [
    "BaseParser",
    "ExtractedPage",
    "ParsedDocument",
    "PDFParser",
    "DOCXParser",
    "TXTParser",
    "get_parser",
]

