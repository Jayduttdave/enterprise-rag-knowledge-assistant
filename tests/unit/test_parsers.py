"""Unit tests for document parsers (PDF, DOCX, TXT)."""

from pathlib import Path
import pytest
from app.core.errors import DocumentExtractionError, UnsupportedFileTypeError
from app.ingestion.parsers.docx import DOCXParser
from app.ingestion.parsers.factory import get_parser
from app.ingestion.parsers.pdf import PDFParser
from app.ingestion.parsers.txt import TXTParser


def test_pdf_parser_success(fixtures_dir: Path):
    """Verify PyMuPDF correctly extracts pages, text, and metadata from valid PDF."""
    pdf_bytes = (fixtures_dir / "sample.pdf").read_bytes()
    parser = PDFParser()
    doc = parser.parse(pdf_bytes, "sample.pdf")

    assert doc.file_type == "pdf"
    assert doc.total_pages == 3
    assert len(doc.pages) == 3

    # Check page numbers (1-indexed)
    assert doc.pages[0].page_number == 1
    assert doc.pages[1].page_number == 2
    assert doc.pages[2].page_number == 3

    # Check text content preserved across pages
    assert "Remote Work & Telecommuting Policy" in doc.pages[0].text
    assert "Mandatory Information Security Controls" in doc.pages[1].text
    assert "Equipment Stipend" in doc.pages[2].text

    assert doc.metadata["page_count"] == 3
    assert doc.metadata["pages_with_text"] == 3


def test_pdf_parser_corrupted_file(fixtures_dir: Path):
    """Verify corrupted PDF triggers DocumentExtractionError."""
    corrupt_bytes = (fixtures_dir / "corrupted.pdf").read_bytes()
    parser = PDFParser()
    with pytest.raises(DocumentExtractionError):
        parser.parse(corrupt_bytes, "corrupted.pdf")


def test_docx_parser_success(fixtures_dir: Path):
    """Verify python-docx extracts paragraphs, headings, and markdown tables."""
    docx_bytes = (fixtures_dir / "sample.docx").read_bytes()
    parser = DOCXParser()
    doc = parser.parse(docx_bytes, "sample.docx")

    assert doc.file_type == "docx"
    assert doc.total_pages == 1
    assert len(doc.pages) == 1

    content = doc.pages[0].text
    assert "# Engineering Standards & Deployment Checklist" in content
    assert "## Pre-Deployment Verification" in content
    assert "- All automated unit and integration tests pass with zero errors." in content

    # Verify table extracted into markdown pipes
    assert "| Service | Environment | SLO Target |" in content
    assert "| FastAPI Gateway | Production | 99.95% |" in content


def test_txt_parser_success(fixtures_dir: Path):
    """Verify TXT parser decodes UTF-8 and returns page model."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    parser = TXTParser()
    doc = parser.parse(txt_bytes, "sample.txt")

    assert doc.file_type == "txt"
    assert doc.total_pages == 1
    assert "Incident Management Runbook" in doc.pages[0].text
    assert "SEV-1: Complete system outage" in doc.pages[0].text
    assert doc.metadata["encoding"] == "utf-8"


def test_txt_parser_empty_file(fixtures_dir: Path):
    """Verify empty text file triggers DocumentExtractionError."""
    empty_bytes = (fixtures_dir / "empty.txt").read_bytes()
    parser = TXTParser()
    with pytest.raises(DocumentExtractionError) as exc:
        parser.parse(empty_bytes, "empty.txt")
    assert "no content" in str(exc.value.message).lower()


def test_parser_factory():
    """Verify get_parser returns expected parser instances."""
    assert isinstance(get_parser("pdf"), PDFParser)
    assert isinstance(get_parser("docx"), DOCXParser)
    assert isinstance(get_parser("txt"), TXTParser)

    with pytest.raises(UnsupportedFileTypeError):
        get_parser("xlsx")

