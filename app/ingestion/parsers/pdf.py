"""High-performance PDF parser using PyMuPDF."""

from typing import Any, Dict
import pymupdf
from app.core.errors import DocumentExtractionError
from app.core.logging import get_logger
from app.ingestion.parsers.base import BaseParser, ExtractedPage, ParsedDocument
from app.ingestion.validator import MAX_PDF_PAGES

logger = get_logger(__name__)


class PDFParser(BaseParser):
    """Parses PDF documents into page-indexed text blocks using PyMuPDF."""

    def parse(self, file_bytes: bytes, filename: str) -> ParsedDocument:
        logger.info(f"Starting PDF parsing for '{filename}' ({len(file_bytes)} bytes)")

        try:
            doc = pymupdf.open(stream=file_bytes, filetype="pdf")
        except Exception as exc:
            logger.error(f"Failed to open PDF stream for '{filename}': {exc}")
            raise DocumentExtractionError(f"Corrupted or invalid PDF file: {str(exc)}") from exc

        try:
            total_pages = len(doc)
            if total_pages == 0:
                raise DocumentExtractionError("PDF contains 0 pages.")
            if total_pages > MAX_PDF_PAGES:
                raise DocumentExtractionError(
                    f"PDF document page count ({total_pages}) exceeds maximum permitted safety limit ({MAX_PDF_PAGES} pages)."
                )

            # Extract document-level metadata
            raw_meta = doc.metadata or {}
            doc_metadata: Dict[str, Any] = {
                "format": "PDF",
                "page_count": total_pages,
                "title": raw_meta.get("title") or None,
                "author": raw_meta.get("author") or None,
                "subject": raw_meta.get("subject") or None,
                "creator": raw_meta.get("creator") or None,
                "producer": raw_meta.get("producer") or None,
                "creation_date": raw_meta.get("creationDate") or None,
                "modification_date": raw_meta.get("modDate") or None,
            }

            extracted_pages = []
            pages_with_text = 0

            for page_index in range(total_pages):
                page_num = page_index + 1
                page = doc[page_index]

                # Extract text using PyMuPDF layout-preserving text extraction
                page_text = page.get_text("text") or ""
                has_text = bool(page_text.strip())

                if has_text:
                    pages_with_text += 1

                page_meta = {
                    "width": round(page.rect.width, 2),
                    "height": round(page.rect.height, 2),
                    "rotation": page.rotation,
                    "has_text": has_text,
                    "char_count": len(page_text),
                }

                extracted_pages.append(
                    ExtractedPage(
                        page_number=page_num,
                        text=page_text,
                        metadata=page_meta,
                    )
                )

            # Quality Check: Ensure at least some text was extractable
            if pages_with_text == 0:
                logger.warning(f"PDF '{filename}' contains {total_pages} pages but 0 extractable text.")
                raise DocumentExtractionError(
                    "PDF document contains no extractable text. The file may consist exclusively of scanned images. "
                    "An OCR pipeline is required to process image-only PDFs."
                )

            doc_metadata["pages_with_text"] = pages_with_text
            doc_metadata["scanned_or_empty_pages"] = total_pages - pages_with_text

            logger.info(
                f"Completed PDF parsing for '{filename}': {total_pages} pages, {pages_with_text} with text",
                extra={"page_count": total_pages, "pages_with_text": pages_with_text},
            )

            return ParsedDocument(
                filename=filename,
                file_type="pdf",
                total_pages=total_pages,
                pages=extracted_pages,
                metadata=doc_metadata,
            )

        finally:
            doc.close()

