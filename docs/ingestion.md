# Document Ingestion Pipeline Specification

## 1. Overview & Architecture

The **Document Ingestion Pipeline** transforms raw unstructured enterprise documents (PDF, DOCX, TXT) into validated, clean, metadata-rich, and page-attributed text chunks ready for vector embeddings and sparse lexical indexing.

```mermaid
flowchart TD
    Upload[Raw File Upload] --> Validate[File & Security Validation]
    Validate -->|Invalid MIME / Oversized / Malicious| Reject[Reject 400 / 413 / 415]
    Validate --> Hash[Compute SHA-256 Hash]
    
    Hash --> DupCheck{Duplicate Check in PostgreSQL}
    DupCheck -->|Hash Exists| DupReject[Reject 409 Conflict]
    
    DupCheck -->|New Hash| Register[Insert Document status=PROCESSING<br/>Create IngestionJob]
    Register --> Parse[Format-Specific Parsing<br/>PyMuPDF / python-docx / TXT]
    
    Parse --> Clean[Deterministic Text Cleaning & Normalization]
    Clean --> Chunk[Token-Aware Intelligent Chunking]
    
    Chunk --> BatchPersist[Batch Insert DocumentChunk Records]
    BatchPersist --> Complete[Update Document status=COMPLETED<br/>Update IngestionJob status=COMPLETED]
    
    Parse -.->|Extraction Error| Fail[Update Document & Job status=FAILED]
    Clean -.->|Empty / Malformed| Fail
    Chunk -.->|Chunking Error| Fail
```

---

## 2. Supported File Formats

| Format | Extractor Engine | Key Capabilities & Extraction Rules |
| :--- | :--- | :--- |
| **PDF (`.pdf`)** | PyMuPDF (`pymupdf`) | Layout-aware extraction preserving exact 1-indexed page boundaries for citation attribution. Extracts title, author, and creation dates from PDF catalog metadata. Detects empty and image-only pages. |
| **DOCX (`.docx`)** | `python-docx` | Extracts hierarchical headings (`# Heading 1`, `## Heading 2`), bullet points, and transforms embedded Word tables into structured Markdown pipe tables (`\| Col 1 \| Col 2 \|`). |
| **TXT (`.txt`)** | Multi-encoding reader | Supports UTF-8 natively with automatic fallback to `latin-1` and `cp1252`. Rejects files with embedded binary null bytes. |

---

## 3. Validation & Security Controls

Security enforcement runs **before** parsing to shield the backend from exploits and resource exhaustion:

1. **Path Traversal Protection**: Filenames are strictly sanitized via `os.path.basename` and regex filtering. Dangerous characters, path separators (`/`, `\`), and directory traversal sequences (`..`) are stripped.
2. **File Size Limits**: Configurable upload limits (`MAX_UPLOAD_SIZE_MB`, default: 25 MB). Oversized files are rejected with `HTTP 413 Content Too Large` before memory consumption.
3. **Magic Byte / Content Signature Verification**:
   - PDF files must contain the `%PDF-` header signature.
   - DOCX files must start with PK zip header (`b"PK\x03\x04"`) and contain valid Office Open XML parts (`[Content_Types].xml`, `word/`).
   - Executable binaries (Windows PE `MZ`, Linux ELF `\x7fELF`) are strictly rejected even if disguised with `.txt` extensions.
4. **Cryptographic Deduplication**: SHA-256 hash calculated over raw file bytes. If an identical document already exists in the database, the upload is rejected with `HTTP 409 Conflict` (`DuplicateDocumentError`).

---

## 4. Text Cleaning & Normalization

The cleaner (`app.ingestion.cleaner.TextCleaner`) executes deterministic normalization while preserving technical syntax:

- **Typographic Symbol Normalization**: Converts smart curly quotes (`“`, `”`, `‘`, `’`) to standard ASCII quotes (`"`, `'`) and typographic em/en dashes (`—`, `–`) to standard hyphens.
- **Line Ending Standardization**: Converts `\r\n` (Windows) and `\r` (Mac) to standard Unix line breaks `\n`.
- **Whitespace Collapsing**: Collapses multiple consecutive horizontal spaces into a single space, while preserving 4-space code indentation.
- **Blank Line Collapsing**: Collapses 3 or more consecutive blank lines into 2 newlines (preserving paragraph boundaries).
- **Preserved Syntax**: URLs, IP addresses, snake_case/camelCase variables, markdown pipe tables, and math equations are strictly preserved.

---

## 5. Token-Aware Intelligent Chunking

Text chunking is performed by `DocumentChunker` using natural semantic boundaries:

```
Semantic Hierarchy:
Paragraphs (\n\n)  -->  Lines (\n)  -->  Sentences (. , ? , !)  -->  Words ( )
```

### Configuration Parameters:
- `chunk_size`: 500 tokens (approx. 2,000 characters).
- `chunk_overlap`: 100 tokens (rolling window overlap across chunks).
- `min_chunk_size`: 30 tokens (prevents isolated headers or page numbers from creating noisy chunks).

### Page Attribution:
Every chunk maintains its originating `page_number` from the physical source document. In Phase 9, this enables citations such as:
> `[1] Employee Remote Work Policy — Page 2`

---

## 6. Persistence & Ingestion Lifecycle

State management is handled transactionally using SQLAlchemy 2.0 Async:

1. **`Document` table**:
   - `id`: UUID primary key.
   - `filename`: Sanitized safe name.
   - `file_hash_sha256`: Unique index for deduplication.
   - `status`: Lifecycle enum (`PENDING` $\to$ `PROCESSING` $\to$ `COMPLETED` / `FAILED`).
   - `doc_metadata`: JSONB containing page count, paragraph count, and parser attributes.
2. **`DocumentChunk` table**:
   - `document_id`: Foreign key with `ON DELETE CASCADE`.
   - `chunk_index`: 0-indexed sequential position.
   - `content`: Clean text payload.
   - `page_number`: Originating page.
   - `token_count`: Token length.
   - `tsv_content`: Full-text search vector.
3. **`IngestionJob` table**:
   - Audits processing duration, total chunks generated, and error messages upon failure.

---

## 7. Known Limitations & Future OCR Roadmap

- **Scanned / Image-Only PDFs**: Currently, PDFs without embedded digital text layers (scanned documents) are detected and rejected with an explicit error: *"PDF document contains no extractable text. Scanned documents require an OCR pipeline."*
- **Future OCR Capability**: When OCR is introduced, Tesseract or Azure AI Vision will be incorporated as an OCR fallback layer for image-only pages without altering the downstream chunking or retrieval contracts.

