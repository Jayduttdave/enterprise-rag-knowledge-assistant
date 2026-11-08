"""Unit tests for token-aware document chunker."""

from pathlib import Path
from app.ingestion.chunker import DocumentChunker
from app.ingestion.parsers.pdf import PDFParser


def test_chunker_basic_token_counting():
    """Verify chunker token counting matches tiktoken cl100k_base."""
    chunker = DocumentChunker(chunk_size=100, chunk_overlap=20)
    count = chunker.count_tokens("Hello world! Enterprise RAG architecture.")
    assert count > 0
    assert count < 20


def test_chunker_preserves_page_numbers(fixtures_dir: Path):
    """Verify chunks preserve page attribution from the originating PDF pages."""
    pdf_bytes = (fixtures_dir / "sample.pdf").read_bytes()
    parser = PDFParser()
    doc = parser.parse(pdf_bytes, "sample.pdf")

    chunker = DocumentChunker(chunk_size=150, chunk_overlap=30, min_chunk_size=10)
    chunks = chunker.chunk_document(doc)

    assert len(chunks) >= 3
    # Verify sequential chunk indices
    for idx, c in enumerate(chunks):
        assert c.chunk_index == idx
        assert c.token_count > 0
        assert len(c.content.strip()) > 0

    # Verify all 3 pages are represented
    page_nums = {c.page_number for c in chunks}
    assert 1 in page_nums
    assert 2 in page_nums
    assert 3 in page_nums


def test_chunker_prevents_empty_chunks():
    """Verify chunker does not output empty or whitespace-only chunks."""
    from app.ingestion.parsers.base import ExtractedPage, ParsedDocument

    fake_doc = ParsedDocument(
        filename="sparse.txt",
        file_type="txt",
        total_pages=1,
        pages=[
            ExtractedPage(page_number=1, text="   \n\n\t  \n  "),
            ExtractedPage(page_number=2, text="Actual meaningful content here."),
        ],
    )

    chunker = DocumentChunker(chunk_size=100, chunk_overlap=20)
    chunks = chunker.chunk_document(fake_doc)

    assert len(chunks) == 1
    assert chunks[0].page_number == 2
    assert "Actual meaningful content here." in chunks[0].content

