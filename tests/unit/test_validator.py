"""Unit tests for file validator and security sanitizer."""

import pytest
from app.core.errors import (
    DocumentTooLargeError,
    InvalidDocumentError,
    UnsupportedFileTypeError,
)
from app.ingestion.validator import (
    compute_sha256,
    sanitize_filename,
    validate_file,
)


def test_sanitize_filename_traversal():
    """Verify filename sanitization removes path traversal and dangerous characters."""
    assert sanitize_filename("../../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_filename("..\\..\\windows\\system32\\calc.exe") == "calc.exe"
    assert sanitize_filename("safe_document.pdf") == "safe_document.pdf"
    assert sanitize_filename("report (2024) [v1].docx") == "report__2024___v1_.docx"
    assert sanitize_filename("") == "unnamed_document"
    assert sanitize_filename("   ") == "unnamed_document"


def test_compute_sha256_deterministic():
    """Verify SHA256 computation is deterministic and accurate."""
    data1 = b"Hello, Enterprise RAG Assistant!"
    data2 = b"Hello, Enterprise RAG Assistant!"
    data3 = b"Different data"

    assert compute_sha256(data1) == compute_sha256(data2)
    assert compute_sha256(data1) != compute_sha256(data3)


def test_validate_file_valid_txt():
    """Verify text file validation succeeds and extracts metadata."""
    content = b"Simple enterprise text policy document."
    filename = "policy.txt"
    safe_name, file_type, sha256, size = validate_file(content, filename, max_size_mb=10)

    assert safe_name == "policy.txt"
    assert file_type == "txt"
    assert len(sha256) == 64
    assert size == len(content)


def test_validate_file_unsupported_extension():
    """Verify unsupported file extension raises UnsupportedFileTypeError."""
    with pytest.raises(UnsupportedFileTypeError) as exc:
        validate_file(b"some data", "archive.zip", allowed_extensions=["pdf", "docx", "txt"])
    assert "Unsupported file format '.zip'" in str(exc.value.message)


def test_validate_file_empty_bytes():
    """Verify empty 0-byte file raises InvalidDocumentError."""
    with pytest.raises(InvalidDocumentError) as exc:
        validate_file(b"", "empty.txt")
    assert "empty" in str(exc.value.message).lower()


def test_validate_file_size_exceeded():
    """Verify file exceeding size limit raises DocumentTooLargeError."""
    # 2 MB content with 1 MB limit
    oversized = b"x" * (2 * 1024 * 1024)
    with pytest.raises(DocumentTooLargeError):
        validate_file(oversized, "large.txt", max_size_mb=1)


def test_validate_file_blocks_executable_magic():
    """Verify binary executables with PE header are rejected even with .txt extension."""
    fake_exe = b"MZ\x90\x00\x03\x00\x00\x00" + b"malicious binary payload"
    with pytest.raises(InvalidDocumentError) as exc:
        validate_file(fake_exe, "malware.txt")
    assert "executable" in str(exc.value.message).lower()
