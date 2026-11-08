"""Structured DOCX document parser using python-docx."""

from io import BytesIO
from typing import Any, Dict, List
import docx
from app.core.errors import DocumentExtractionError
from app.core.logging import get_logger
from app.ingestion.parsers.base import BaseParser, ExtractedPage, ParsedDocument

logger = get_logger(__name__)


class DOCXParser(BaseParser):
    """Parses DOCX documents into structured text while preserving headings, lists, and tables."""

    def parse(self, file_bytes: bytes, filename: str) -> ParsedDocument:
        logger.info(f"Starting DOCX parsing for '{filename}' ({len(file_bytes)} bytes)")

        try:
            doc = docx.Document(BytesIO(file_bytes))
        except Exception as exc:
            logger.error(f"Failed to open DOCX archive for '{filename}': {exc}")
            raise DocumentExtractionError(f"Corrupted or invalid DOCX file: {str(exc)}") from exc

        # Extract core properties
        doc_metadata: Dict[str, Any] = {"format": "DOCX"}
        try:
            props = doc.core_properties
            doc_metadata.update(
                {
                    "title": props.title or None,
                    "author": props.author or None,
                    "subject": props.subject or None,
                    "creation_date": props.created.isoformat() if props.created else None,
                    "modification_date": props.modified.isoformat() if props.modified else None,
                }
            )
        except Exception as prop_err:
            logger.debug(f"Could not read DOCX core properties: {prop_err}")

        text_blocks: List[str] = []

        # Iterate through paragraphs and tables in order of document flow
        # In python-docx, doc.paragraphs and doc.tables are exposed.
        # To maintain structure, we process all paragraphs and format headings appropriately
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            style_name = para.style.name.lower() if para.style else ""
            if "heading 1" in style_name:
                text_blocks.append(f"# {text}")
            elif "heading 2" in style_name:
                text_blocks.append(f"## {text}")
            elif "heading 3" in style_name:
                text_blocks.append(f"### {text}")
            elif "list" in style_name or "bullet" in style_name:
                text_blocks.append(f"- {text}")
            else:
                text_blocks.append(text)

        # Extract tables as markdown formatted text
        for table in doc.tables:
            table_lines: List[str] = []
            rows = table.rows
            if not rows:
                continue

            for row_idx, row in enumerate(rows):
                row_cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
                # Filter out completely empty rows
                if not any(row_cells):
                    continue

                table_lines.append("| " + " | ".join(row_cells) + " |")

                # If first row is header, insert separator row
                if row_idx == 0:
                    separator = "| " + " | ".join(["---"] * len(row_cells)) + " |"
                    table_lines.append(separator)

            if table_lines:
                table_md = "\n".join(table_lines)
                text_blocks.append(f"\n{table_md}\n")

        full_content = "\n\n".join(text_blocks).strip()

        if not full_content:
            logger.warning(f"DOCX '{filename}' contains no readable text or tables.")
            raise DocumentExtractionError("DOCX document contains no extractable text or tables.")

        extracted_page = ExtractedPage(
            page_number=1,  # DOCX does not have native fixed pagination in XML representation
            text=full_content,
            metadata={
                "paragraph_count": len(doc.paragraphs),
                "table_count": len(doc.tables),
                "char_count": len(full_content),
            },
        )

        doc_metadata["paragraph_count"] = len(doc.paragraphs)
        doc_metadata["table_count"] = len(doc.tables)

        logger.info(
            f"Completed DOCX parsing for '{filename}': {len(doc.paragraphs)} paragraphs, {len(doc.tables)} tables"
        )

        return ParsedDocument(
            filename=filename,
            file_type="docx",
            total_pages=1,
            pages=[extracted_page],
            metadata=doc_metadata,
        )

