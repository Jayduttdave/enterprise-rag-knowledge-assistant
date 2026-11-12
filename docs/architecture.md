# Enterprise RAG Knowledge Assistant — System Architecture

## 1. Executive Summary

The **Enterprise RAG Knowledge Assistant** is an enterprise-grade retrieval-augmented generation (RAG) platform designed to ingest corporate documents (PDF, DOCX, TXT), index them using hybrid search (dense semantic vector search combined with PostgreSQL full-text search), apply cross-encoder reranking, and synthesize verifiable, grounded answers via configurable LLMs.

A key design requirement is **strict hallucination prevention**: the system operates on an "evidence-first" contract. When the retrieved evidence is insufficient to answer a user's prompt, the system refuses to speculate, explicitly stating that the knowledge base lacks the requisite information.

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    User([User / Browser])
    
    subgraph Frontend ["Presentation Layer"]
        UI["Modern Web Application (React / Next.js)<br/>• Chat & Citations<br/>• Document Explorer<br/>• Search Inspector<br/>• Evaluation Dashboard"]
    end
    
    subgraph API ["Application Layer (FastAPI)"]
        Gateway["API Gateway / Router<br/>• CORS & Rate Limiting<br/>• Request Tracing (UUID)<br/>• Error Handling"]
        DocIngest["Document Ingestion Engine<br/>• MIME Validation<br/>• PyMuPDF / python-docx<br/>• Recursive / Semantic Chunking"]
        EmbedService["Embedding Service<br/>• Sentence-Transformers<br/>• Batch Processing<br/>• Model Abstraction"]
        Retriever["Hybrid Retrieval Engine<br/>• pgvector Cosine Search<br/>• PostgreSQL Full-Text (tsvector)<br/>• Reciprocal Rank Fusion (RRF)"]
        Reranker["Cross-Encoder Reranker<br/>• Relevance Scoring<br/>• Top-K Context Filter"]
        LLMOrchestrator["LLM Orchestration & Guardrails<br/>• Grounding Prompt<br/>• Provider Abstraction (Ollama / Azure / OpenAI)<br/>• Citation Verification"]
        EvalEngine["RAG Evaluation Engine<br/>• Recall@K & MRR<br/>• Faithfulness & Groundedness<br/>• Latency & Cost Tracking"]
    end

    subgraph Storage ["Persistence Layer (PostgreSQL + pgvector)"]
        DB[(PostgreSQL 16)]
        DocTable[("documents (metadata, status, hash)")]
        ChunkTable[("document_chunks (content, page, vector, tsv)")]
        EvalTable[("evaluation_runs & results")]
        HNSWIndex[("HNSW / IVFFlat Vector Index")]
        GINIndex[("GIN Full-Text Index")]
    end

    User <--> UI
    UI <--> Gateway
    Gateway --> DocIngest
    Gateway --> Retriever
    Gateway --> LLMOrchestrator
    Gateway --> EvalEngine
    
    DocIngest --> EmbedService
    EmbedService --> ChunkTable
    DocIngest --> DocTable
    
    Retriever <--> HNSWIndex
    Retriever <--> GINIndex
    Retriever --> Reranker
    Reranker --> LLMOrchestrator
    LLMOrchestrator --> DB
    EvalEngine --> Retriever
    EvalEngine --> LLMOrchestrator
    EvalEngine --> EvalTable
```

---

## 3. Core Pipelines and Data Flows

### 3.1 Document Ingestion Flow

The ingestion pipeline transforms raw unstructured documents into structured, searchable chunks with both vector embeddings and lexical search tokens.

```mermaid
sequenceDiagram
    autonumber
    actor Admin as User / Admin
    participant API as FastAPI Ingestion Endpoint
    participant Val as File Validator
    participant Ext as Text Extractor (PyMuPDF / Docx / TXT)
    participant Cln as Text Cleaner & Normalizer
    participant Chk as Intelligent Chunker
    participant Emb as Embedding Service
    participant DB as PostgreSQL + pgvector

    Admin->>API: POST /api/v1/documents/upload (file, metadata)
    API->>Val: Validate MIME type, size limit, filename sanitization
    Val-->>API: File validated & SHA256 computed
    API->>DB: Check for duplicate SHA256 hash
    alt Duplicate Detected
        API-->>Admin: 409 Conflict (Document already ingested)
    else New Document
        API->>DB: Insert document record (status='PROCESSING')
        API->>Ext: Extract raw text & structural pages
        Ext-->>Cln: Extracted text blocks with page offsets
        Cln-->>Chk: Cleaned text without whitespace anomalies
        Chk->>Chk: Split into chunk tokens with semantic overlap
        Chk->>Emb: Batch compute vector embeddings (e.g. all-MiniLM-L6-v2)
        Emb-->>Chk: Vector representations (dim=384 / 768 / 1536)
        Chk->>DB: Transactional batch insert into document_chunks (embedding, tsv, metadata)
        API->>DB: Update document status='COMPLETED'
        API-->>Admin: Ingestion complete response (doc_id, chunk_count)
    end
```

### 3.2 Query, Hybrid Retrieval & Reranking Flow

To achieve high recall across domain-specific jargon, abbreviations, and semantic inquiries, the system implements **Reciprocal Rank Fusion (RRF)** over vector search and full-text search, followed by a **Cross-Encoder Reranker**.

```mermaid
flowchart TD
    Q[User Query] --> EmbedQ[Query Embedding Generation]
    Q --> LexQ[Query Lexical Normalization to_tsquery]

    EmbedQ --> VecSearch["Dense Vector Search<br/>(pgvector cosine distance <=>)"]
    LexQ --> SparseSearch["PostgreSQL Full-Text / Sparse Lexical Search<br/>(ts_rank_cd)"]

    VecSearch --> VecRank["Vector Candidates (Top 25)"]
    SparseSearch --> SparseRank["Sparse Keyword Candidates (Top 25)"]

    VecRank & SparseRank --> RRF["Reciprocal Rank Fusion (RRF)<br/>Score = SUM( 1 / (k + rank_i) )"]
    RRF --> CandSet["Fused Candidates (Top 15)"]

    CandSet --> Reranker["Cross-Encoder Reranker<br/>(Scores query-chunk pairs jointly)"]
    Reranker --> FinalTopK["Final Context Window (Top 3-5 Chunks)"]
```

*For detailed architectural specifications, pgvector cosine distance metrics, and baseline latency benchmarks for the dense retrieval layer, refer to [Vector Retrieval Specification](retrieval.md). For PostgreSQL full-text search, GIN indexing, and cover-density ranking, refer to [Lexical Retrieval Specification](lexical-retrieval.md). For hybrid retrieval, Reciprocal Rank Fusion formulation, and candidate pool sizing, refer to [Hybrid Retrieval Specification](hybrid-retrieval.md). For cross-encoder precision reranking, self-attention pair scoring, and empirical latency benchmarks, refer to [Cross-Encoder Reranking Specification](cross-encoder-reranking.md).*

### 3.3 Generation, Grounding & Citation Verification Flow

The generation layer enforces evidence boundaries. The LLM is provided with numbered context blocks and instructed to synthesize an answer referencing specific indices, or declare that the evidence is insufficient.

```mermaid
sequenceDiagram
    autonumber
    actor User as User
    participant App as RAG Orchestrator
    participant Ret as Hybrid Retriever + Reranker
    participant Prompt as Context Builder
    participant LLM as LLM Provider (Ollama / Azure / OpenAI)
    participant Guard as Citation Verifier

    User->>App: POST /api/v1/chat (query, session_id)
    App->>Ret: Retrieve top relevant chunks
    Ret-->>App: Top chunks with relevance scores & metadata
    
    alt Max relevance score below confidence threshold
        App-->>User: Refusal response: "The knowledge base does not contain sufficient information to answer your query."
    else Sufficient relevance
        App->>Prompt: Build structured prompt with tagged context [Chunk 1], [Chunk 2]
        Prompt->>LLM: Generate structured response (Pydantic schema)
        LLM-->>App: Raw response with citations [Chunk 1], [Chunk 2]
        App->>Guard: Verify citations against actual retrieved chunk IDs
        Guard-->>App: Grounded payload with validated citations, page numbers, and excerpts
        App-->>User: Return answer + verified source citations
    end
```

*For detailed architectural specifications, strict grounding contracts, prompt injection defenses, provider abstractions, token budgeting, and empirical latency benchmarks for the generation pipeline, refer to [Grounded Generation Specification](grounded-generation.md). For independent claim extraction, citation validation, authentic excerpt matching, contradiction detection, and citation coverage rules, refer to [Citation & Evidence Verification Specification](citation-evidence-verification.md).*

---

## 4. Database Architecture & Schema

PostgreSQL 16 with the `pgvector` extension serves as the single source of truth for all transactional entities, document metadata, chunk text, full-text inverted indices, and high-dimensional embeddings.

```mermaid
erDiagram
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : "contains"
    DOCUMENTS ||--o{ INGESTION_JOBS : "tracks"
    EVALUATION_RUNS ||--o{ EVALUATION_RESULTS : "produces"

    DOCUMENTS {
        uuid id PK
        string filename
        string original_filename
        string file_type
        int file_size_bytes
        string file_hash_sha256 UK
        string status
        jsonb metadata
        timestamp created_at
        timestamp updated_at
    }

    DOCUMENT_CHUNKS {
        uuid id PK
        uuid document_id FK
        int chunk_index
        text content
        int page_number
        int token_count
        vector embedding "HNSW Indexed"
        tsvector tsv_content "GIN Indexed"
        jsonb chunk_metadata
        timestamp created_at
    }

    INGESTION_JOBS {
        uuid id PK
        uuid document_id FK
        string status
        text error_message
        int total_chunks
        timestamp started_at
        timestamp completed_at
    }

    EVALUATION_RUNS {
        uuid id PK
        string run_name
        string pipeline_configuration
        float avg_recall_at_k
        float avg_mrr
        float avg_faithfulness
        float avg_latency_ms
        timestamp created_at
    }

    EVALUATION_RESULTS {
        uuid id PK
        uuid run_id FK
        string query
        jsonb retrieved_chunk_ids
        jsonb expected_chunk_ids
        float recall
        float reciprocal_rank
        float faithfulness_score
        float latency_ms
        boolean passed
    }
```

---

## 5. Technology Stack & Component Boundaries

| Layer | Technology | Justification |
| :--- | :--- | :--- |
| **API Framework** | FastAPI (Python 3.12+) | High-throughput asynchronous endpoints, automatic OpenAPI schema generation, native Pydantic v2 validation. |
| **Relational & Vector DB** | PostgreSQL 16 + `pgvector` | Eliminates architectural drift between separate vector DBs and relational stores. Unified ACID transactions, HNSW vector search, and tsvector full-text search in one engine. |
| **ORM / Migration** | SQLAlchemy 2.0 (Async) + Alembic | Modern type-safe declarative models, async connection pooling (`asyncpg`), reproducible versioned database migrations. |
| **Document Processing** | PyMuPDF, python-docx, native TXT | High-speed, robust PDF extraction preserving page numbers, character coordinates, and table structures. |
| **Embeddings** | Sentence-Transformers (`all-MiniLM-L6-v2` default) | Fast, highly accurate dense semantic representations; configurable to larger models or cloud embedding APIs without code modification. |
| **Reranking** | Cross-Encoder (`ms-marco-MiniLM-L-6-v2`) | Scores query-document pairs jointly with full cross-attention for superior top-K precision. |
| **LLM Layer** | Abstract Provider Interface (Ollama, OpenAI, Azure OpenAI) | Zero vendor lock-in; switch between zero-cost local inference (Ollama) and enterprise cloud APIs via environment variables. |
| **Frontend** | React / Next.js, Tailwind CSS, Lucide icons | Responsive, accessible, enterprise SaaS design aesthetic with zero student-project fluff. |
| **Containerization** | Docker, Multi-stage builds, Docker Compose | Reproducible environments across local development and production cloud deployment. |

---

## 6. Deployment Architecture

### 6.1 Local Development (Docker Compose)
- **App Service**: FastAPI running on Python 3.12, exposed on port 8000.
- **Database Service**: `pgvector/pgvector:pg16` on port 5432 with persistent volume mounts.
- **Frontend Service**: Next.js development server on port 3000.

### 6.2 Production Architecture (Azure / Cloud Ready)
- **Container Registry**: Azure Container Registry (ACR).
- **Backend Compute**: Azure Container Apps (serverless scaling, HTTPS termination, health probes).
- **Database**: Azure Database for PostgreSQL Flexible Server with `pgvector` extension enabled.
- **Frontend**: Azure Static Web Apps or Container Apps.
- **Secrets Management**: Azure Key Vault injected via environment variables at runtime.

---

## 7. Observability, Security & Safety Guarantees

1. **Request Tracing**: Every inbound request receives an `X-Request-ID` UUID logged across database queries, vector retrieval steps, and LLM completions.
2. **Deterministic Citations**: Generated answers must reference valid `chunk_id` and `document_id` instances present in the retrieved candidate set.
3. **No Secret Leakage**: Zero API keys or internal credentials logged or committed; environment configuration verified at application startup.
4. **Resilient Health Probes**: `GET /health` tests actual database connectivity (`SELECT 1`), verifies the `vector` extension, and reports component readiness.

---

## 8. Evaluation Framework & Quality Guardrails

The system integrates an automated evaluation engine for continuous quality assurance and regression detection:
- **Comprehensive Reference**: Detailed metrics, mathematical formulations, and strategy ablations are documented in [`docs/rag-evaluation.md`](file:///d:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/docs/rag-evaluation.md).
- **Retrieval Metrics**: Recall@K, Precision@K, Hit Rate@K, MRR, and NDCG@K.
- **Evidence Faithfulness**: Claim-level groundedness, unsupported claim ratios, refusal accuracy, and contradiction detection.
- **Citation Precision**: Verification of inline source markers against retrieved context.
- **Regression Guardrails**: Automated CI quality gates asserting metrics against configurable thresholds.

---

## 9. Production REST API Layer & Middleware Pipeline

Phase 11 hardens the API surface into an enterprise-grade production layer with strict contracts:

### 9.1 Middleware Architecture Stack

Inbound HTTP requests flow through a layered middleware stack:

```mermaid
graph TD
    Client[HTTP Client] --> RequestContext[RequestContextMiddleware<br/>Injects/Sanitizes X-Request-ID<br/>Measures X-Process-Time-Ms]
    RequestContext --> SecurityHeaders[SecurityHeadersMiddleware<br/>OWASP Defensive Headers]
    SecurityHeaders --> PayloadBounding[PayloadLimitMiddleware<br/>Rejects JSON Bodies > 2 MB with 413]
    PayloadBounding --> CORSMiddleware[CORSMiddleware<br/>Origins, Headers, Methods]
    CORSMiddleware --> ExceptionShield[Global Exception Shield<br/>Sanitizes 500s, Maps Exceptions]
    ExceptionShield --> Endpoints[FastAPI Route Handlers<br/>Auth + Rate Limiting Dependencies]
```

### 9.2 Security & Authentication Abstractions
- **Authentication**: Supported via `X-API-Key` or `Authorization: Bearer <key>`. Comparisons use `hmac.compare_digest` to prevent timing attacks. Disabled gracefully in development via `AUTH_ENABLED=false`.
- **Identity Abstraction**: Authenticated identity is resolved into an `AuthenticatedPrincipal` bound to `request.state.principal`.
- **Security Headers**: Injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
- **Zero Stack Leakage**: Unhandled exceptions are logged with correlation IDs, but clients receive only an opaque `INTERNAL_ERROR` envelope.

### 9.3 Rate Limiting & Resource Protection
- **Sliding-Window Monotonic Limiting**: `InMemoryRateLimiter` enforces sliding-window quotas with thread-safe locks and periodic bucket cleanup.
- **Multi-Replica Production Disclosure**: The in-memory limiter is process-local. For horizontal Kubernetes clusters, it is designed to be replaced by a Redis-backed rate limiter.
- **Tiering**: Dual-tier rate limiting separates lightweight read/search queries (100 req / 60s) from expensive generation and ingestion operations (20 req / 60s).
- **Graceful Throttling**: Exceeded quotas return HTTP `429 Too Many Requests` with RFC 7231 `Retry-After` headers.

### 9.4 Production Health Probes
- **`/health`**: Comprehensive deep health check evaluating PostgreSQL connectivity, query latency, pgvector extension, and component statuses. Returns 503 when degraded.
- **`/ready`**: Kubernetes traffic readiness check probing critical traffic-serving dependencies.
- **`/live`**: Kubernetes worker process liveness check reporting uptime without downstream database overhead.
- **`/ping`**: Low-overhead heartbeat check for load balancers.
- **`/api/v1/info`**: Operational metadata disclosing software versions and feature flags.



