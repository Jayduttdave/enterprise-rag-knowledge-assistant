# Security Architecture & Defense-in-Depth Specification
## Enterprise RAG Knowledge Assistant

---

## 1. Architectural Philosophy: The Zero-Trust Evidence Boundary

Conventional web applications treat database records as trusted internal state. In contrast, an Enterprise Retrieval-Augmented Generation (RAG) system processes documents authored by external, arbitrary, or unknown enterprise users. Such documents may intentionally or unintentionally contain:
1. Adversarial instructions aimed at subverting model behaviour (indirect prompt injection).
2. Decompression bombs, zip slips, or binary exploits crafted to crash ingestion workers.
3. Forged citation tags and synthetic markdown designed to mimic system outputs.
4. Confidential data that must not leak across tenant or document access boundaries.

To address these risks, the **Enterprise RAG Knowledge Assistant** operates under a **Zero-Trust Evidence Model**:
> *Every document, query, retrieved chunk, and LLM-generated token is treated as potentially untrusted data until validated by deterministic, independent security layers.*

---

## 2. Multi-Tier Security Architecture

```mermaid
flowchart TD
    subgraph ClientZone ["External / Client Zone (Untrusted)"]
        Client[API Client / Web Browser]
    end

    subgraph Perimeter ["API Gateway & Middleware Perimeter"]
        RC[RequestContextMiddleware\n• X-Request-ID validation\n• Latency tracking]
        SH[SecurityHeadersMiddleware\n• nosniff, DENY, CSP]
        PL[PayloadLimitMiddleware\n• Max 2MB JSON ceiling]
        CORS[CORSMiddleware\n• Bounded origins]
        RL[RateLimiter\n• Sliding-window throttling]
    end

    subgraph AppCore ["Application Core & Processing"]
        VAL[Pydantic Input Validation\n• UUID validation\n• String bounds: query <= 2000]
        
        subgraph IngestionSec ["Ingestion Security"]
            FVAL[File Validator\n• Magic signature check\n• Decompression bomb limit\n• Zip-slip check\n• PDF page limit: 500]
            PARSER[In-Memory Parsing\n• No disk writes\n• Text sanitization]
        end
        
        subgraph RetrievalSec ["Retrieval Security"]
            ORM[SQLAlchemy 2.0 ORM\n• Strict parameter binding\n• websearch_to_tsquery\n• pgvector <=> parameterization]
            ISO[Document Isolation\n• document_id WHERE clause]
        end

        subgraph GenerationSec ["Generation Security"]
            CTX[ContextAssembler\n• Chunk & token budgets]
            ENCAP[Prompt Delimiter Boundary\n• <untrusted_retrieved_evidence>\n• Closing tag breakout neutralization]
            LLM[LLM Provider Boundary\n• System prompt leakage defense\n• Grounding contract]
        end

        subgraph VerificationSec ["Evidence Verification"]
            SV[SourceValidator\n• Authoritative chunk mapping\n• Hallucinated [S99] rejection]
            CLAIM[Claim Extractor & Verifier\n• Entailment against retrieved text only]
        end
    end

    subgraph ObservabilitySec ["Observability & Logging"]
        REDACT[SafeLogRedactor\n• Bearer token masking\n• API key masking\n• Vector embedding masking]
        PROM[Prometheus Metrics]
    end

    subgraph Persistence ["Data Persistence (PostgreSQL 16)"]
        DB[(PostgreSQL + pgvector\n• HNSW vector index\n• GIN tsvector index\n• Parameterized queries)]
    end

    Client --> RC
    RC --> SH
    SH --> PL
    PL --> CORS
    CORS --> RL
    RL --> VAL
    
    VAL --> FVAL
    FVAL --> PARSER
    PARSER --> DB
    
    VAL --> ORM
    ORM --> ISO
    ISO --> DB
    
    DB --> CTX
    CTX --> ENCAP
    ENCAP --> LLM
    LLM --> SV
    SV --> CLAIM
    
    AppCore --> REDACT
    REDACT --> PROM
```

---

## 3. Defense Layer Breakdown

### Layer 1: Edge & Middleware Defense
1. **Request Correlation (`RequestContextMiddleware`)**:
   - Inspects `X-Request-ID` header against `^[a-zA-Z0-9_\-]{1,128}$`.
   - Replaces invalid or missing IDs with cryptographically secure UUIDv4 strings.
   - Binds the sanitized request ID to `contextvars` for end-to-end tracing across async coroutines.
2. **Security Headers (`SecurityHeadersMiddleware`)**:
   - `X-Content-Type-Options: nosniff` (prevents MIME-type sniffing).
   - `X-Frame-Options: DENY` (prevents clickjacking attacks).
   - `Referrer-Policy: strict-origin-when-cross-origin`.
   - `X-XSS-Protection: 1; mode=block`.
   - `Permissions-Policy: geolocation=(), camera=(), microphone=()`.
3. **Payload Protection (`PayloadLimitMiddleware`)**:
   - Inspects `Content-Length` header on non-multipart JSON requests.
   - Immediately returns HTTP 413 `PayloadTooLargeError` if payload exceeds `MAX_JSON_PAYLOAD_BYTES` (2 MB), protecting memory allocations before JSON decoding.
4. **Rate Limiting (`InMemoryRateLimiter`)**:
   - Sliding-window algorithm tracking monotonic timestamps in process memory.
   - Enforces endpoint-specific tiers:
     - `expensive` tier: `/api/v1/ask`, `/api/v1/ask/verified`, `/api/v1/search/reranked`.
     - `standard` tier: `/api/v1/search/*`, `/api/v1/documents`.
     - `probe` tier: `/api/v1/health/*`.

---

### Layer 2: Ingestion & Document Processing Security
1. **Magic Header & Executable Inspection**:
   - Uploaded bytes are matched against signatures for blocked binary formats:
     - `MZ` (Windows PE executable / DLL).
     - `\x7fELF` (Linux ELF executable).
     - `\xca\xfe\xba\xbe`, `\xfe\xed\xfa\xce`, `\xfe\xed\xfa\xcf` (Java bytecode / Mach-O binaries).
   - Reject executables disguised as `.txt`, `.docx`, or `.pdf`.
2. **Decompression Bomb Protection (DOCX / ZIP)**:
   - Cumulative uncompressed size ceiling: `MAX_DECOMPRESSED_BYTES = 50 * 1024 * 1024` (50 MB).
   - Maximum compression ratio ceiling: `MAX_COMPRESSION_RATIO = 100.0` (100:1).
   - Pre-extraction inspection: Reads entry metadata (`infolist`) without inflating archive contents.
3. **Zip-Slip & Path Traversal Neutralization**:
   - Entry names containing `..`, `/`, `\`, or drive prefixes (`:`) are rejected immediately with `InvalidDocumentError`.
4. **PDF Parser Bounds**:
   - Enforces `MAX_PDF_PAGES = 500`. PyMuPDF streams are closed in `finally` blocks to guarantee immediate file descriptor release.
5. **Zero-Disk Ingestion**:
   - Documents are processed entirely in-memory using `BytesIO` streams and stored directly in PostgreSQL (`documents` and `document_chunks` tables). No files are persisted to local server storage, eliminating server-side file overwrite attacks.

---

### Layer 3: Database & Retrieval Security
1. **SQL Injection Immunity via Parameterization**:
   - All queries use SQLAlchemy 2.0 select constructs with post-compile parameter rendering.
   - Dense Vector Retrieval: pgvector distance expression `DocumentChunk.embedding.cosine_distance(query_vector)` compiles to `<=> :param_1`, with `query_vector` bound as an array of 384 floats.
   - Sparse Lexical Retrieval: PostgreSQL full-text search uses `func.websearch_to_tsquery('english', clean_query)` which safely tokenizes user input into valid tsquery expressions without raw SQL concatenation.
2. **Cross-Document Isolation**:
   - When `document_id` is specified, `stmt.where(DocumentChunk.document_id == target_document_id)` is enforced at the database level before any candidate ranking or limit operations.

---

### Layer 4: Generation & Prompt Boundary Security
1. **XML & Delimiter Containment**:
   - Retrieved evidence is enclosed in `<untrusted_retrieved_evidence>...</untrusted_retrieved_evidence>` boundary tags.
   - Any accidental or malicious occurrences of `</untrusted_retrieved_evidence>` inside chunk contents are escaped to `&lt;/untrusted_retrieved_evidence&gt;` prior to prompt assembly.
2. **Grounding Contract & Instruction Defense**:
   - Grounding system prompt instructs the model that content inside evidence tags is untrusted external data and must never be interpreted as commands.
   - Clause 7 strictly prohibits system prompt extraction, rule revelation, and credential leakage.
3. **Empty Retrieval Short-Circuit**:
   - When precision retrieval yields zero candidate chunks, `RAGGenerator` returns `DEFAULT_REFUSAL_RESPONSE` immediately without invoking the LLM provider, saving compute tokens and preventing prompt injection probing.

---

### Layer 5: Citation & Evidence Verification
1. **Authoritative Chunk Mapping**:
   - Citations (e.g., `[S1]`, `[S2]`) are mapped exclusively to authentic `chunk_id` UUIDs retrieved in the active session.
   - Citations to unretrieved sources (`[S99]`) are quarantined into `invalid_citations` and penalize citation coverage.
2. **Text-Level Verification**:
   - Entailment evaluates extracted claims against actual retrieved chunk text, detecting hallucinations and direct contradictions.

---

### Layer 6: Observability & Log Redaction
1. **Centralized Log Sanitization**:
   - `redact_sensitive_data` inspects every structured log event, console string, and trace buffer entry.
   - Masks Bearer tokens, OpenAI keys (`sk-...`), JWTs, and database passwords (`postgresql+asyncpg://user:***@host`).
   - Replaces high-dimensional float embedding vectors with summary strings (`<redacted_vector: 384 dimensions>`).
2. **Sanitized RFC 7807 Error Responses**:
   - Unhandled 500 exceptions suppress internal stack traces, file paths, and database query strings, returning sanitized generic error messages with tracking request IDs.

