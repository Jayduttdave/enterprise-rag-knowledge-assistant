"""Plain text document parser with multi-encoding fallback."""

from app.core.errors import DocumentExtractionError
from app.core.logging import get_logger
from app.ingestion.parsers.base import BaseParser, ExtractedPage, ParsedDocument

logger = get_logger(__name__)


class TXTParser(BaseParser):
    """Parses plain text files supporting UTF-8 with automatic fallback decoders."""

    ENCODINGS = ["utf-8", "utf-8-sig", "latin-1", "cp1252", "iso-8859-1"]

    def parse(self, file_bytes: bytes, filename: str) -> ParsedDocument:
        logger.info(f"Starting TXT parsing for '{filename}' ({len(file_bytes)} bytes)")

        if not file_bytes or not file_bytes.strip():
            raise DocumentExtractionError("Text document contains no content.")

        decoded_text = None
        used_encoding = None

        for encoding in self.ENCODINGS:
            try:
                decoded_text = file_bytes.decode(encoding)
                used_encoding = encoding
                break
            except UnicodeDecodeError:
                continue

        if decoded_text is None:
            logger.error(f"Failed to decode text file '{filename}' with any supported encoding.")
            raise DocumentExtractionError(
                f"Failed to decode text file '{filename}'. Ensure the file is encoded in UTF-8 or standard Latin text."
            )

        if not decoded_text.strip():
            raise DocumentExtractionError("Text document contains only whitespace characters.")

        extracted_page = ExtractedPage(
            page_number=1,
            text=decoded_text,
            metadata={
                "encoding": used_encoding,
                "line_count": len(decoded_text.splitlines()),
                "char_count": len(decoded_text),
            },
        )

        doc_metadata = {
            "format": "TXT",
            "encoding": used_encoding,
            "line_count": len(decoded_text.splitlines()),
        }

        logger.info(
            f"Completed TXT parsing for '{filename}' using encoding '{used_encoding}' "
            f"({len(decoded_text)} chars)"
        )

        return ParsedDocument(
            filename=filename,
            file_type="txt",
            total_pages=1,
            pages=[extracted_page],
            metadata=doc_metadata,
        )

