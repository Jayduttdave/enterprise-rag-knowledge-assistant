# Engineering Roadmap & Future Enhancements

This document outlines prioritized, technically feasible architectural milestones designed to evolve the **Enterprise RAG Knowledge Assistant** from its current single-node production-grade baseline into a high-throughput, globally distributed enterprise system.

All items listed below are explicitly designated as **Target Architecture / Future Milestones** to ensure complete transparency regarding the current state of implementation.

---

## Roadmap Milestone Matrix

```
Current Baseline (v1.0.0)
├── Hybrid Precision Retrieval (pgvector HNSW + FTS GIN + RRF + Cross-Encoder)
├── Grounded RAG Generation + Deterministic Citation Verification
├── Full Observability Suite (Prometheus Metrics + OpenTelemetry Traces + Structured Logs)
└── Security Hardening (JWT Auth, RBAC, PII Redaction, Input Guardrails, Container Security)
         │
         ▼
Phase 1: High-Throughput Inference & Distributed State (v1.1)
├── Redis-backed Distributed Rate Limiting & Session State
├── INT8 ONNX Runtime Quantization for Embeddings and Cross-Encoder
└── PgBouncer Connection Pooling for Scaled DB Concurrency
         │
         ▼
Phase 2: Advanced Document Intelligence & Asynchronous Ingestion (v1.2)
├── Asynchronous Ingestion Worker Fleet (Celery / Redis Streams)
├── Layout-Aware Document Parsing (Docling / Marker)
└── Tesseract OCR Fallback for Scanned PDFs and Complex Tables
         │
         ▼
Phase 3: Deep Verification & Semantic Guardrails (v1.3)
├── DeBERTa-v3 Natural Language Inference (NLI) Verification Pipeline
├── Automated Multi-Query Expansion & Hypothetical Document Embeddings (HyDE)
└── Dynamic Context Compression via LLMLingua
         │
         ▼
Phase 4: Multi-Tenant Enterprise Scale (v2.0)
├── PostgreSQL Row-Level Security (RLS) for Isolated Multi-Tenancy
├── Partitioned pgvector Tables for 10M+ Chunk Workloads
└── Multi-Cluster Kubernetes Deployment with Istio Service Mesh
```

---

## Detailed Milestone Specifications

### Milestone 1: High-Throughput Inference & Distributed State (v1.1)

#### 1.1 Redis-Backed Distributed Services
* **Objective**: Eliminate process-local memory boundaries to support seamless horizontal pod autoscaling (HPA).
* **Technical Design**:
  - Replace the in-process sliding token bucket rate limiter with a Redis cluster backing using atomic Lua scripts.
  - Implement Redis for cross-replica caching of frequent query embedding vectors and search results (TTL: 15 minutes, cache-invalidation on document modification).
  - Centralize distributed request tracing buffers and shared session states.

#### 1.2 ONNX Runtime & INT8 Quantization
* **Objective**: Reduce CPU inference latency by 60–75% without compromising retrieval recall.
* **Technical Design**:
  - Export `all-MiniLM-L6-v2` and `ms-marco-MiniLM-L-6-v2` to Open Neural Network Exchange (ONNX) format.
  - Apply dynamic INT8 quantization to model weights, reducing memory footprint from ~210 MB to ~55 MB.
  - Benchmarked target: Compress cross-encoder reranking latency from ~175 ms down to <45 ms on standard x86 CPU cores.

#### 1.3 Enterprise Connection Pooling
* **Objective**: Guard PostgreSQL against connection pool exhaustion under high concurrent load.
* **Technical Design**: Deploy PgBouncer in transaction pooling mode between FastAPI workers and PostgreSQL, allowing 100+ API replicas to share a pool of 25 physical database connections.

---

### Milestone 2: Advanced Document Intelligence & Async Ingestion (v1.2)

#### 2.1 Decoupled Asynchronous Processing Pipeline
* **Objective**: Prevent API worker blocking during heavy ingestion tasks and support bulk document uploading (10,000+ files).
* **Technical Design**:
  - Introduce Celery or ARQ task workers backed by Redis or RabbitMQ.
  - Convert `/api/v1/documents/upload` to return an immediate `202 Accepted` with a job tracking ID.
  - Expose a websocket or polling endpoint (`/api/v1/jobs/{job_id}`) reporting ingestion stages: `PARSING` $\rightarrow$ `CHUNKING` $\rightarrow$ `EMBEDDING` $\rightarrow$ `INDEXING` $\rightarrow$ `READY`.

#### 2.2 Layout-Aware Parsing & OCR Integration
* **Objective**: Support complex enterprise documents including scanned PDFs, multi-column research papers, and financial spreadsheets.
* **Technical Design**:
  - Integrate layout-analysis tooling (such as Docling or Marker) to preserve reading order across multi-column texts.
  - Extract structured tables into clean Markdown or HTML table formats rather than flattened text lines.
  - Add Tesseract OCR / PaddleOCR as a fallback stage for rasterized PDF pages.

---

### Milestone 3: Deep Verification & Semantic Guardrails (v1.3)

#### 3.1 Neural NLI Evidence Verification
* **Objective**: Upgrade citation verification from deterministic lexical overlap to true semantic entailment.
* **Technical Design**:
  - Introduce a lightweight Natural Language Inference (NLI) cross-encoder model (e.g., `cross-encoder/nli-deberta-v3-small`).
  - For each generated claim $C_i$ citing source $S_j$, evaluate premise $S_j$ against hypothesis $C_i$.
  - Output three-way classification probabilities: `Entailment`, `Neutral`, `Contradiction`.
  - Enforce automated rejection or warning if the contradiction score exceeds 0.15.

#### 3.2 Advanced Retrieval Transformations (HyDE & Multi-Query)
* **Objective**: Overcome vocabulary mismatch and under-specified user prompts.
* **Technical Design**:
  - Generate 3 query reformulations using an instruction-tuned LLM prompt.
  - Implement Hypothetical Document Embeddings (HyDE) for exploratory queries, generating a synthetic ideal answer and performing dense retrieval against the hypothetical embedding.
  - Merge multi-query results using an extended RRF fusion algorithm.

---

### Milestone 4: Multi-Tenant Enterprise Scale (v2.0)

#### 4.1 Granular Multi-Tenancy via PostgreSQL Row-Level Security (RLS)
* **Objective**: Provide mathematically verifiable data isolation between enterprise departments or organizational clients.
* **Technical Design**:
  - Enable PostgreSQL RLS on `documents`, `document_chunks`, and `audit_logs` tables.
  - Set PostgreSQL session variable `SET LOCAL app.current_tenant_id = :tenant_id` at the start of each SQLAlchemy async transaction.
  - Prevent cross-tenant data leakage at the database engine level, even in the event of an application logic vulnerability.

#### 4.2 Large-Scale Vector Partitioning
* **Objective**: Scale beyond 10 million vector chunks while keeping index memory footprints sub-linear.
* **Technical Design**:
  - Partition `document_chunks` using PostgreSQL declarative partitioning based on `tenant_id` or date ranges.
  - Build local HNSW indexes per partition rather than a monolithic global index, reducing cache misses during tenant-isolated queries.

---

## Feasibility and Prioritization Matrix

| Milestone | Complexity | Impact | Primary Dependencies | Status |
| :--- | :---: | :---: | :--- | :--- |
| **INT8 ONNX Quantization** | Low | High | ONNX Runtime, Optimum | Planned (v1.1) |
| **Redis Distributed Rate Limiting** | Low | High | Redis, async-limiter | Planned (v1.1) |
| **Async Celery Ingestion** | Medium | High | Redis/RabbitMQ, Celery | Planned (v1.2) |
| **OCR & Layout-Aware Parsing** | Medium | Medium | Tesseract, Docling | Planned (v1.2) |
| **Neural NLI Verification** | Medium | High | DeBERTa-v3, PyTorch | Planned (v1.3) |
| **PostgreSQL RLS Multi-Tenancy** | High | High | PostgreSQL 16 RLS, Alembic | Planned (v2.0) |
| **Partitioned Vector Storage** | High | Medium | pgvector, Citus/Timescale | Planned (v2.0) |
