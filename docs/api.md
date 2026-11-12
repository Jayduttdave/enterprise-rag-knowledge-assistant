# REST API Reference Manual — Enterprise RAG Knowledge Assistant

This document provides complete production reference documentation for the Enterprise RAG Knowledge Assistant REST API layer.

---

## 1. Overview & Architecture Standards

The API provides high-performance, strongly typed HTTP interfaces to all system capabilities, including document ingestion, semantic vector retrieval, sparse lexical retrieval, Reciprocal Rank Fusion (RRF), cross-encoder reranking, grounded answer generation, claim-level evidence verification, and automated evaluation benchmarking.

### Core Contracts & Guarantees
- **Strict Versioning**: All operational endpoints are prefixed under `/api/v1`.
- **Request Tracing**: Every response returns `X-Request-ID` and execution latency `X-Process-Time-Ms`.
- **Predictable Error Envelope**: Errors consistently return an RFC 7807-inspired schema with a machine-readable code, diagnostic details, and correlation metadata.
- **Defensive Headers**: OWASP recommended HTTP headers are automatically injected on all responses.
- **Process-Local Rate Limiting**: Token-efficient sliding-window rate limiting protects against resource exhaustion.
- **Zero Information Leakage**: 500-level internal errors are sanitized; sensitive stack traces and database credentials are never exposed in responses.

---

## 2. Server Base URLs & Prefixes

| Scope | Path / Prefix | Description |
| :--- | :--- | :--- |
| **API Version 1** | `/api/v1` | Primary API prefix for business capabilities |
| **Interactive Docs** | `/docs` | OpenAPI Swagger UI |
| **ReDoc UI** | `/redoc` | OpenAPI ReDoc UI |
| **OpenAPI Schema** | `/openapi.json` | Complete OpenAPI 3.1 JSON specification |
| **System Root** | `/` | Service discovery index and hypermedia links |
| **System Probes** | `/health`, `/ready`, `/live`, `/ping` | Container orchestrator health endpoints |

---

## 3. Authentication & Security

The system supports API Key authentication via request headers or Bearer tokens.

### Configuration
Controlled via environment variables:
```bash
AUTH_ENABLED=true
API_KEYS=["secret-key-prod-001", "secret-key-prod-002"]
API_KEY_HEADER=X-API-Key
```

When `AUTH_ENABLED=false` (development default), all endpoints allow anonymous access and assign an `anonymous-dev-user` principal.

### Supplying Credentials
Clients can authenticate via either of the following headers:
1. Custom Header:
   ```http
   X-API-Key: secret-key-prod-001
   ```
2. Standard Authorization Bearer:
   ```http
   Authorization: Bearer secret-key-prod-001
   ```

Key comparison is performed using constant-time `hmac.compare_digest` to prevent timing attacks. Rejected keys are securely fingerprinted (first 8 characters of SHA-256) in server audit logs without storing raw keys.

---

## 4. Rate Limiting Architecture

The API employs a sliding-window monotonic timestamp rate limiter (`InMemoryRateLimiter`).

> [!WARNING]
> **Process-Local Architecture Disclosure**: The current rate limiter is process-local and in-memory. In a horizontally scaled production deployment with multiple worker processes or Kubernetes pods, replace `InMemoryRateLimiter` with a distributed backend (e.g., Redis cluster) to synchronize quotas across replicas.

### Rate Limiting Tiers

| Tier | Window | Limit | Endpoints Protected |
| :--- | :--- | :--- | :--- |
| **Default** | 60 seconds | 100 requests | `GET /api/v1/documents`, `POST /api/v1/search/vector`, `POST /api/v1/search/lexical`, `POST /api/v1/search/hybrid` |
| **Expensive** | 60 seconds | 20 requests | `POST /api/v1/documents`, `POST /api/v1/search/reranked`, `POST /api/v1/ask`, `POST /api/v1/ask/verified`, `POST /api/v1/evaluation/run` |

### Telemetry Headers
Every response includes real-time rate limit headers:
- `X-RateLimit-Limit`: Maximum requests permitted in window.
- `X-RateLimit-Remaining`: Remaining request quota.
- `X-RateLimit-Window`: Sliding window duration (e.g., `60s`).

When a client exceeds quota, the server returns HTTP `429 Too Many Requests` along with a standard `Retry-After: <seconds>` header.

---

## 5. Standard Error Model

All non-2xx responses adhere to the standard error envelope:

```json
{
  "success": false,
  "error": {
    "code": "NOT_FOUND",
    "message": "Document 'f47ac10b-58cc-4372-a567-0e02b2c3d479' was not found",
    "details": {
      "document_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479"
    },
    "type": "DocumentNotFoundError"
  },
  "meta": {
    "request_id": "8f3b25e7-a9a2-4a0b-93bf-4375b472e359"
  }
}
```

### Standard Error Codes

| Status Code | Error Code | Description |
| :--- | :--- | :--- |
| **400** | `BAD_REQUEST` | Malformed request syntax or parameters |
| **401** | `AUTHENTICATION_REQUIRED` | Missing or invalid API key credentials |
| **403** | `AUTHORIZATION_FAILED` | Principal lacks permission for requested action |
| **404** | `NOT_FOUND` | Document or report resource not found |
| **409** | `CONFLICT` | Duplicate file hash collision during ingestion |
| **413** | `PAYLOAD_TOO_LARGE` | JSON request payload exceeds limit (2 MB) or document exceeds 50 MB |
| **415** | `UNSUPPORTED_MEDIA_TYPE` | Unsupported file type uploaded (only PDF, DOCX, TXT allowed) |
| **422** | `VALIDATION_ERROR` | Schema validation error with field diagnostics |
| **429** | `RATE_LIMITED` | Quota exceeded; check `Retry-After` header |
| **500** | `INTERNAL_ERROR` | Unhandled server exception (stack trace sanitized) |
| **503** | `SERVICE_UNAVAILABLE` | Downstream database, embedding provider, or LLM unavailable |
| **504** | `GATEWAY_TIMEOUT` | Generation or processing exceeded timeout deadline |

---

## 6. Endpoints Reference

### 6.1 System Probes & Discovery

#### `GET /health`
Comprehensive system health check probing database latency, pgvector extension, and service readiness.
- **Status Codes**: `200 OK` (healthy), `503 Service Unavailable` (degraded).
- **Example Response**:
```json
{
  "status": "healthy",
  "app_name": "Enterprise RAG Knowledge Assistant",
  "version": "0.1.0",
  "environment": "production",
  "timestamp": "2026-11-12T17:00:00Z",
  "database": {
    "status": "healthy",
    "latency_ms": 1.15,
    "database": "PostgreSQL",
    "pgvector_installed": true,
    "error": null
  },
  "services": {
    "api": "healthy",
    "database": "healthy",
    "embeddings": "sentence-transformers:all-MiniLM-L6-v2",
    "llm": "ollama:llama3:8b"
  }
}
```

#### `GET /ready`
Fast Kubernetes readiness probe verifying whether the instance can receive traffic.
- **Status Codes**: `200 OK` (ready), `503 Service Unavailable` (not ready).

#### `GET /live`
Lightweight Kubernetes liveness probe verifying process responsiveness without downstream database overhead.
- **Status Codes**: `200 OK`.

#### `GET /ping`
Immediate pong check for ingress load balancers.
- **Status Codes**: `200 OK`.

#### `GET /api/v1/info`
Returns deployment metadata, active model versions, and feature flags.

---

### 6.2 Document Ingestion API

#### `POST /api/v1/documents`
Upload and process a document file (PDF, DOCX, or TXT).
- **Content-Type**: `multipart/form-data`
- **Rate Limit**: Expensive (20 req / 60s)
- **Parameters**: `file` (binary form file)
- **Response**: `201 Created`
```json
{
  "document_id": "4282365c-6b3a-4467-932f-a0352ef2049e",
  "filename": "annual_report_2026.pdf",
  "file_type": "pdf",
  "file_size_bytes": 1048576,
  "status": "COMPLETED",
  "total_chunks": 42,
  "created_at": "2026-11-12T17:00:00Z"
}
```

#### `GET /api/v1/documents`
List all ingested documents with pagination.
- **Parameters**:
  - `skip` (int, default `0`, ge `0`): Records to skip.
  - `limit` (int, default `50`, ge `1`, le `100`): Maximum records to return.
  - `page` (int, optional, ge `1`): 1-indexed page number.
  - `page_size` (int, optional, ge `1`, le `100`): Alternative page size.
- **Response**: `200 OK`
```json
{
  "documents": [
    {
      "id": "4282365c-6b3a-4467-932f-a0352ef2049e",
      "filename": "annual_report_2026.pdf",
      "file_type": "pdf",
      "file_size_bytes": 1048576,
      "status": "COMPLETED",
      "total_chunks": 42,
      "created_at": "2026-11-12T17:00:00Z"
    }
  ],
  "total_count": 1,
  "skip": 0,
  "limit": 50,
  "page": 1,
  "page_size": 1,
  "has_more": false
}
```

#### `GET /api/v1/documents/{document_id}`
Retrieve details, chunk counts, and metadata for a specific document.

#### `DELETE /api/v1/documents/{document_id}`
Delete a document and cascade-delete all corresponding chunks and vector embeddings.

---

### 6.3 Retrieval & Search API

The API provides 5 search endpoints supporting different retrieval stages:

1. `POST /api/v1/search`: Default search endpoint (routes to semantic vector retrieval).
2. `POST /api/v1/search/vector`: Dense semantic vector search via pgvector and HNSW index.
3. `POST /api/v1/search/lexical`: Sparse lexical full-text search via PostgreSQL tsvector and GIN index.
4. `POST /api/v1/search/hybrid`: Hybrid search combining vector + lexical search via Reciprocal Rank Fusion (RRF).
5. `POST /api/v1/search/reranked`: Two-stage precision retrieval applying cross-encoder reranking over hybrid candidates.

#### `POST /api/v1/search/reranked` (Example Request & Response)
```http
POST /api/v1/search/reranked HTTP/1.1
Content-Type: application/json

{
  "query": "How is Reciprocal Rank Fusion calculated?",
  "top_k": 3,
  "candidate_k": 20,
  "rerank_top_k": 10
}
```

```json
{
  "query": "How is Reciprocal Rank Fusion calculated?",
  "results": [
    {
      "chunk_id": "550e8400-e29b-41d4-a716-446655440000",
      "document_id": "4282365c-6b3a-4467-932f-a0352ef2049e",
      "content": "RRF assigns candidate score RRF(d) = sum(1 / (k + rank_i(d))) across vector and lexical ranked lists.",
      "score": 0.9412,
      "rank": 1,
      "initial_rank": 1,
      "rrf_score": 0.0322,
      "provenance": "both"
    }
  ],
  "retrieval_strategy": "reranked",
  "reranker_model": "cross-encoder/ms-marco-MiniLM-L-6-v2",
  "candidate_pool_size": 20,
  "rerank_candidates_count": 10,
  "rerank_duration_ms": 28.4
}
```

---

### 6.4 Grounded Generation & Evidence Verification API

#### `POST /api/v1/ask`
Execute standard grounded generation. Retrieves evidence, checks prompt injection boundaries, and generates a grounded response strictly based on retrieved enterprise documents.

```http
POST /api/v1/ask HTTP/1.1
Content-Type: application/json

{
  "query": "What is the primary vector similarity metric used?",
  "top_k": 5
}
```

```json
{
  "query": "What is the primary vector similarity metric used?",
  "answer": "The system utilizes cosine similarity calculated against 384-dimensional normalized vectors stored in PostgreSQL with pgvector [Source: architecture.pdf, Page 3].",
  "retrieved_sources": [
    {
      "chunk_id": "550e8400-e29b-41d4-a716-446655440000",
      "document_id": "4282365c-6b3a-4467-932f-a0352ef2049e",
      "filename": "architecture.pdf",
      "page_number": 3,
      "chunk_index": 4,
      "score": 0.92,
      "rank": 1
    }
  ],
  "refusal": false,
  "metadata": {
    "llm_provider": "ollama",
    "llm_model": "llama3:8b",
    "generation_duration_ms": 72.2
  }
}
```

#### `POST /api/v1/ask/verified`
Execute grounded generation with independent, claim-level evidence verification:
- Extracts atomic claims from the generated answer.
- Validates citation bracket syntax and verifies cited chunks exist in retrieved evidence.
- Evaluates factual entailment (`SUPPORTED`, `UNSUPPORTED`, `CONTRADICTED`).
- Computes deterministic citation coverage.

```http
POST /api/v1/ask/verified HTTP/1.1
Content-Type: application/json

{
  "query": "Explain how RRF combines vector and lexical search.",
  "top_k": 5,
  "verify": true
}
```

---

### 6.5 Evaluation & Benchmark API

#### `POST /api/v1/evaluation/run`
Trigger an automated evaluation run across a benchmark dataset.
- **Query Parameters**:
  - `dataset_version` (str, default `"v1"`): Dataset filename identifier.
  - `mode` (`retrieval_only` or `full`): Execution mode.
  - `strategy` (`vector`, `lexical`, `hybrid`, `reranked`): Retrieval pipeline.
  - `top_k` (int, default `5`): Evaluation top-k depth.

#### `GET /api/v1/evaluation/reports`
List all generated evaluation JSON reports saved in `evaluation/reports/`.

#### `GET /api/v1/evaluation/reports/{report_filename}`
Retrieve the full JSON payload of a specific evaluation benchmark report. Sanitized against directory traversal (`..` path injection).

---

## 7. Security Header Specifications

Every HTTP response emits defensive headers:

```http
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
X-XSS-Protection: 1; mode=block
Permissions-Policy: geolocation=(), camera=(), microphone=()
```

CORS is managed via FastAPI `CORSMiddleware` supporting configurable allowed origins, methods, and headers.
