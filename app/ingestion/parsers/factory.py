"""Parser factory providing format-specific document parsers."""

from typing import Dict, Type
from app.core.errors import UnsupportedFileTypeError
from app.ingestion.parsers.base import BaseParser
from app.ingestion.parsers.docx import DOCXParser
from app.ingestion.parsers.pdf import PDFParser
from app.ingestion.parsers.txt import TXTParser

PARSER_REGISTRY: Dict[str, Type[BaseParser]] = {
    "pdf": PDFParser,
    "docx": DOCXParser,
    "txt": TXTParser,
}


def get_parser(file_type: str) -> BaseParser:
    """Retrieve the appropriate parser instance for a given file type."""
    normalized_type = file_type.lower().strip()
    parser_cls = PARSER_REGISTRY.get(normalized_type)
    if not parser_cls:
        raise UnsupportedFileTypeError(
            extension=normalized_type,
            allowed=list(PARSER_REGISTRY.keys()),
        )
    return parser_cls()

