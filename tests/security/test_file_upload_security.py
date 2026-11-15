"""Security tests for file upload, parser defenses, and payload inspection."""

import io
import zipfile
import pytest
from unittest.mock import MagicMock, patch

from app.core.errors import (
    DocumentExtractionError,
    DocumentTooLargeError,
    InvalidDocumentError,
    UnsupportedFileTypeError,
)
from app.ingestion.parsers.pdf import PDFParser
from app.ingestion.validator import (
    EXECUTABLE_MAGICS,
    MAX_COMPRESSION_RATIO,
    MAX_DECOMPRESSED_BYTES,
    MAX_PDF_PAGES,
    inspect_file_content,
    sanitize_filename,
    validate_file,
)


def _create_mock_docx(entries: dict[str, bytes]) -> bytes:
    """Helper to create a valid in-memory zip archive representing a docx."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


class TestFileUploadSecurity:
    """Rigorous verification of file ingestion security controls."""

    def test_decompression_bomb_total_size_rejection(self):
        """Verify that archives with excessive decompressed size are rejected."""
        # Create an archive where entries claim/exceed MAX_DECOMPRESSED_BYTES
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", b"<Types/>")
            zf.writestr("word/document.xml", b"<doc/>")
            # Create a 51MB zero-filled entry (compresses down to a few kilobytes)
            zf.writestr("word/large_data.xml", b"\x00" * (MAX_DECOMPRESSED_BYTES + 1024))

        bomb_bytes = buf.getvalue()
        with pytest.raises(InvalidDocumentError) as exc_info:
            inspect_file_content(bomb_bytes, "docx")
        assert "decompression bomb protection" in str(exc_info.value).lower()
        assert "exceeds safety limit" in str(exc_info.value).lower()

    def test_decompression_bomb_ratio_rejection(self):
        """Verify that archives with extreme compression ratios are rejected."""
        # Create highly compressible entry > 1MB uncompressed
        uncompressed_size = 5 * 1024 * 1024  # 5 MB
        compressed_buf = io.BytesIO()
        with zipfile.ZipFile(compressed_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", b"<Types/>")
            zf.writestr("word/document.xml", b"<doc/>")
            zf.writestr("word/zeros.xml", b"0" * uncompressed_size)

        payload = compressed_buf.getvalue()
        # Ensure our payload exceeds the ratio check if ratio > MAX_COMPRESSION_RATIO
        ratio = uncompressed_size / len(payload)
        if ratio > MAX_COMPRESSION_RATIO:
            with pytest.raises(InvalidDocumentError) as exc_info:
                inspect_file_content(payload, "docx")
            assert "compression ratio" in str(exc_info.value).lower()

    def test_zip_slip_path_traversal_rejection(self):
        """Verify that archives containing path traversal entry names are rejected."""
        malicious_entries = [
            "../../etc/passwd",
            "..\\..\\windows\\system32\\calc.exe",
            "/absolute/root/override.xml",
            "\\absolute\\win\\path.xml",
            "C:\\windows\\system32\\drivers.sys",
        ]
        for bad_entry in malicious_entries:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("[Content_Types].xml", b"<Types/>")
                zf.writestr("word/document.xml", b"<doc/>")
                zf.writestr(bad_entry, b"malicious content")

            archive_bytes = buf.getvalue()
            with pytest.raises(InvalidDocumentError) as exc_info:
                inspect_file_content(archive_bytes, "docx")
            assert "unsafe path traversal" in str(exc_info.value).lower()

    @pytest.mark.parametrize("magic", EXECUTABLE_MAGICS)
    def test_executable_binary_magic_rejection_across_extensions(self, magic):
        """Verify that executable binary headers are rejected regardless of file extension."""
        malicious_payload = magic + b"\x00\x00malicious binary executable payload"
        for ext in ["txt", "pdf", "docx"]:
            with pytest.raises(InvalidDocumentError) as exc_info:
                inspect_file_content(malicious_payload, ext)
            assert "blocked executable binary format" in str(exc_info.value).lower()

    def test_pdf_magic_header_enforcement(self):
        """Verify that files claiming to be PDF without %PDF- header are rejected."""
        fake_pdf = b"This is just plain text claiming to be a PDF document."
        with pytest.raises(InvalidDocumentError) as exc_info:
            inspect_file_content(fake_pdf, "pdf")
        assert "valid pdf signature header" in str(exc_info.value).lower()

    def test_txt_null_byte_binary_rejection(self):
        """Verify that text files with embedded binary null bytes are rejected."""
        binary_text = b"Normal header line\n\x00\x01\x02\x03\x00\x00corrupt binary"
        with pytest.raises(InvalidDocumentError) as exc_info:
            inspect_file_content(binary_text, "txt")
        assert "binary null bytes" in str(exc_info.value).lower()

    def test_empty_file_rejection(self):
        """Verify that zero-byte files are rejected."""
        with pytest.raises(InvalidDocumentError) as exc_info:
            inspect_file_content(b"", "txt")
        assert "empty (0 bytes)" in str(exc_info.value).lower()

    def test_oversized_file_upload_rejection(self):
        """Verify that files exceeding maximum upload limit raise DocumentTooLargeError."""
        oversized_data = b"x" * (11 * 1024 * 1024)
        with pytest.raises(DocumentTooLargeError):
            validate_file(oversized_data, "large.txt", max_size_mb=10)

    def test_unsupported_file_extension_rejection(self):
        """Verify that disallowed extensions are rejected immediately."""
        dangerous_extensions = ["archive.zip", "script.sh", "app.exe", "page.html", "doc.js"]
        for filename in dangerous_extensions:
            with pytest.raises(UnsupportedFileTypeError):
                validate_file(b"some content", filename)

    def test_pdf_max_page_count_limit(self):
        """Verify that PDF files exceeding MAX_PDF_PAGES are safely rejected by PDFParser."""
        parser = PDFParser()
        mock_doc = MagicMock()
        mock_doc.__len__.return_value = MAX_PDF_PAGES + 1

        with patch("pymupdf.open", return_value=mock_doc):
            with pytest.raises(DocumentExtractionError) as exc_info:
                parser.parse(b"%PDF-1.4 dummy content", "huge.pdf")
            assert f"exceeds maximum permitted safety limit ({MAX_PDF_PAGES} pages)" in str(exc_info.value)

    def test_filename_sanitization_defense(self):
        """Verify comprehensive filename path traversal and injection sanitization."""
        test_cases = [
            ("../../etc/shadow", "shadow"),
            ("..\\..\\windows\\system32\\cmd.exe", "cmd.exe"),
            ("/var/log/syslog", "syslog"),
            ("file\x00name.pdf", "filename.pdf"),
            ("semi;colon&pipe|injection.txt", "semi_colon_pipe_injection.txt"),
            ("normal-report_2026.v1.pdf", "normal-report_2026.v1.pdf"),
            ("", "unnamed_document"),
            ("   ", "unnamed_document"),
            ("a" * 300 + ".txt", ("a" * 300)[:255]),
        ]
        for raw, expected in test_cases:
            assert sanitize_filename(raw) == expected

