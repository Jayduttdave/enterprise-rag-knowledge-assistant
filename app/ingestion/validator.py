"""Document file validation, sanitization, and security inspection."""

import hashlib
import os
import re
import zipfile
from io import BytesIO
from typing import List, Tuple
from app.core.errors import (
    DocumentTooLargeError,
    InvalidDocumentError,
    UnsupportedFileTypeError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

# File signatures / magic numbers
PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"
EXECUTABLE_MAGICS = [
    b"MZ",           # Windows PE executable
    b"\x7fELF",      # Linux ELF executable
    b"\xca\xfe\xba\xbe", # Java class / Mach-O universal
    b"\xfe\xed\xfa\xce", # Mach-O 32-bit
    b"\xfe\xed\xfa\xcf", # Mach-O 64-bit
]

# Decompression bomb and resource exhaustion safety limits
MAX_DECOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MB max uncompressed DOCX payload
MAX_COMPRESSION_RATIO = 100.0             # 100:1 max compression ratio
MAX_PDF_PAGES = 500                       # 500 pages maximum per PDF document


def sanitize_filename(filename: str) -> str:
    """Sanitize user-provided filename to prevent path traversal and shell injection."""
    if not filename or not filename.strip():
        return "unnamed_document"

    # Strip directory components (handles both POSIX and Windows separators)
    clean_name = os.path.basename(filename.replace("\\", "/"))

    # Remove null bytes and non-printable characters
    clean_name = re.sub(r"[\x00-\x1f\x7f]", "", clean_name)

    # Disallow path traversal patterns
    clean_name = re.sub(r"\.\.+", ".", clean_name)

    # Allow alphanumeric, dashes, underscores, and dots only
    clean_name = re.sub(r"[^a-zA-Z0-9._-]", "_", clean_name).strip("._")

    if not clean_name:
        return "unnamed_document"

    # Limit filename length to 255 chars
    return clean_name[:255]


def compute_sha256(file_bytes: bytes) -> str:
    """Compute cryptographic SHA-256 hash of file content."""
    hasher = hashlib.sha256()
    hasher.update(file_bytes)
    return hasher.hexdigest()


def inspect_file_content(file_bytes: bytes, file_type: str) -> None:
    """Inspect binary header and content structure for format compliance and security."""
    if len(file_bytes) == 0:
        raise InvalidDocumentError("Uploaded file is completely empty (0 bytes).")

    # Reject known binary executable formats immediately
    for magic in EXECUTABLE_MAGICS:
        if file_bytes.startswith(magic):
            raise InvalidDocumentError("File content matches blocked executable binary format.")

    if file_type == "pdf":
        # Standard PDF files start with %PDF- (or within first 1024 bytes)
        header = file_bytes[:1024]
        if PDF_MAGIC not in header:
            raise InvalidDocumentError("File does not contain a valid PDF signature header.")

    elif file_type == "docx":
        # DOCX is a zip archive containing [Content_Types].xml and word/document.xml
        if not file_bytes.startswith(ZIP_MAGIC):
            raise InvalidDocumentError("File does not contain a valid DOCX package signature.")
        try:
            with zipfile.ZipFile(BytesIO(file_bytes), "r") as zf:
                namelist = zf.namelist()
                if "[Content_Types].xml" not in namelist or not any(n.startswith("word/") for n in namelist):
                    raise InvalidDocumentError("ZIP structure is missing standard DOCX document parts.")

                # Decompression bomb and zip-slip / path traversal protection
                total_uncompressed = 0
                for info in zf.infolist():
                    name = info.filename
                    if name.startswith("/") or name.startswith("\\") or ".." in name or ":" in name:
                        raise InvalidDocumentError("DOCX package contains unsafe path traversal in file entry.")
                    total_uncompressed += info.file_size

                if total_uncompressed > MAX_DECOMPRESSED_BYTES:
                    raise InvalidDocumentError(
                        f"DOCX uncompressed size ({total_uncompressed} bytes) exceeds safety limit of {MAX_DECOMPRESSED_BYTES} bytes (decompression bomb protection)."
                    )
                if len(file_bytes) > 0 and total_uncompressed > 1024 * 1024:
                    ratio = total_uncompressed / len(file_bytes)
                    if ratio > MAX_COMPRESSION_RATIO:
                        raise InvalidDocumentError(
                            f"DOCX compression ratio ({ratio:.1f}:1) exceeds safety threshold of {MAX_COMPRESSION_RATIO}:1 (decompression bomb protection)."
                        )
        except zipfile.BadZipFile:
            raise InvalidDocumentError("Corrupted or invalid DOCX archive structure.")

    elif file_type == "txt":
        # Plain text must not contain embedded null bytes (indicative of binary/executable payload)
        if b"\x00" in file_bytes[:4096]:
            raise InvalidDocumentError("Text file contains binary null bytes and cannot be parsed as plain text.")


def validate_file(
    file_bytes: bytes,
    original_filename: str,
    max_size_mb: int = 25,
    allowed_extensions: List[str] = None,
) -> Tuple[str, str, str, int]:
    """
    Validate uploaded file against size, format, extension, and integrity constraints.
    
    Returns:
        Tuple of (safe_filename, file_type, sha256_hash, file_size_bytes)
    """
    if allowed_extensions is None:
        allowed_extensions = ["pdf", "docx", "txt"]

    # 1. Size verification
    file_size_bytes = len(file_bytes)
    max_bytes = max_size_mb * 1024 * 1024
    if file_size_bytes > max_bytes:
        logger.warning(
            f"Upload rejected: {file_size_bytes} bytes exceeds {max_bytes} bytes limit",
            extra={"size_bytes": file_size_bytes, "max_bytes": max_bytes},
        )
        raise DocumentTooLargeError(size_bytes=file_size_bytes, max_mb=max_size_mb)

    # 2. Filename sanitization and extension extraction
    safe_filename = sanitize_filename(original_filename)
    if "." not in safe_filename:
        raise UnsupportedFileTypeError(extension="unknown", allowed=allowed_extensions)

    file_extension = safe_filename.rsplit(".", 1)[-1].lower()
    if file_extension not in allowed_extensions:
        logger.warning(
            f"Upload rejected: unsupported extension '.{file_extension}'",
            extra={"extension": file_extension, "allowed": allowed_extensions},
        )
        raise UnsupportedFileTypeError(extension=file_extension, allowed=allowed_extensions)

    # 3. Content signature validation
    inspect_file_content(file_bytes, file_extension)

    # 4. Hash calculation
    sha256_hash = compute_sha256(file_bytes)

    return safe_filename, file_extension, sha256_hash, file_size_bytes

