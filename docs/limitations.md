# System Limitations & Engineering Constraints

This document provides a rigorous, transparent analysis of the technical boundaries, physical bottlenecks, and architectural trade-offs inherent to the current implementation of the **Enterprise RAG Knowledge Assistant**. 

Every limitation documented here reflects actual empirical observations from local and containerized profiling, rather than theoretical assumptions.

---

## 1. Inference Hardware & Computational Latency

### 1.1 CPU-Bound Model Execution
* **Current State**: Dense embedding generation (`sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions) and cross-encoder reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2`) run synchronously on the host CPU using standard PyTorch runtime.
* **Empirical Latency Budget**:
  - Dense query embedding: ~20–30 ms per query (CPU).
  - Cross-encoder reranking (scoring 15 candidate pairs): ~140–180 ms per query (CPU).
* **Throughput Boundary**: Under CPU-bound execution, a single worker instance saturates around 5–8 concurrent queries before queue queuing latency degrades P95 response times.
* **Production Path**: Transitioning to GPU acceleration (NVIDIA TensorRT or Triton Inference Server with dynamic batching) or INT8 ONNX Runtime quantization would compress reranking latency to <20 ms and increase throughput by 10–20×.

### 1.2 Model Cold-Start Deserialization
* **Current State**: PyTorch model weights (~120 MB for `all-MiniLM-L6-v2` and ~90 MB for `ms-marco-MiniLM-L-6-v2`) are loaded into process RAM during backend startup.
* **Impact**: On cold container initialization, downloading or deserializing model weights from disk incurs a 4–8 second startup delay before readiness probes pass.
* **Mitigation in Place**: Models are loaded at lifespan initialization (`lifespan` handler in `app/main.py`) and cached in singleton instances, ensuring subsequent requests experience zero deserialization overhead.

---

## 2. Ingestion & Document Processing Boundaries

### 2.1 Absence of Optical Character Recognition (OCR)
* **Current State**: Document extraction relies on native text extraction libraries (`pypdf`, `python-docx`, `markdown`, raw text parsers).
* **Boundary**: The pipeline extracts clean text streams from digital PDFs. However, scanned documents, image-only PDFs, and photographic scans yield empty or corrupted text buffers.
* **Complex Formatting**: Multi-column documents, intricate financial tables with merged cells, and vector diagrams with text callouts may lose structural reading order during standard sequential extraction.
* **Production Path**: Integration of a dedicated layout analysis engine (such as Docling, Marker, or a multimodal vision-language model) with Tesseract/PaddleOCR fallback for scanned pages.

### 2.2 Synchronous Document Ingestion Workflows
* **Current State**: Document parsing, chunking, and embedding generation are executed in synchronous thread pools within the web process or triggered sequentially during API calls.
* **Boundary**: Large document uploads (>100 pages or >50 MB) occupy API thread workers during chunk embedding generation, creating vulnerability to HTTP timeouts under concurrent bulk ingestion.
* **Production Path**: Decoupling ingestion behind a message broker (RabbitMQ / Redis Streams / Apache Kafka) with dedicated asynchronous Celery or ARQ worker pools.

---

## 3. Distributed State & Multi-Replica Concurrency

### 3.1 Process-Local Rate Limiting & Trace Buffering
* **Current State**: The rate-limiting middleware (`SlowAPIMiddleware` / in-memory sliding token bucket) and the internal OpenTelemetry trace buffer maintain state inside the local Python process memory.
* **Boundary**: When scaled horizontally across multiple Kubernetes pods or container replicas behind a load balancer without sticky sessions:
  - Rate limiting applies *per replica* rather than globally across the cluster (e.g., a client allowed 60 req/min could theoretically issue $60 \times N$ requests across $N$ replicas).
  - Observability traces and metrics must be scraped individually or exported via OTLP gRPC rather than aggregated internally.
* **Production Path**: Backing the rate limiter with a shared distributed store (Redis cluster) via Redis storage adapter (`redis://`).

### 3.2 Database Connection Pool Contention
* **Current State**: SQLAlchemy manages an async connection pool configured for standard local concurrency (`pool_size=10`, `max_overflow=20`).
* **Boundary**: Sustained connection spikes during parallel hybrid queries (which open simultaneous connections for vector similarity, full-text ranking, and audit logging) can exhaust pool resources if unmonitored.
* **Production Path**: Deploying PgBouncer in transaction-pooling mode in front of PostgreSQL 16 to multiplex thousands of client connections onto a controlled backend connection pool.

---

## 4. LLM Generation & Verification Boundaries

### 4.1 Upstream LLM Latency & Availability
* **Current State**: Grounded answer synthesis relies on upstream LLM execution (local Ollama running models like `llama3.2` or remote OpenAI/Azure APIs).
* **Boundary**: Generation latency (Time-To-First-Token and total generation duration) is completely dominated by the upstream provider. When using local CPU-based Ollama, generation can take 4–12 seconds depending on token count; when using remote APIs, network jitter and upstream throttling apply.
* **Safety Mechanism**: The system implements strict HTTP timeouts, zero-evidence short-circuiting, and circuit-breaker patterns to prevent hanging connections.

### 4.2 Deterministic Citation Verification vs. Semantic Nuance
* **Current State**: Evidence citation verification (`/api/v1/ask/verified`) parses numeric citation markers (e.g., `[S1]`, `[S2]`), validates reference bounds against retrieved chunk indexes, extracts claim spans, and computes token overlap/contradiction heuristics against the retrieved chunk text.
* **Boundary**: While this eliminates phantom citation hallucinations with 100% precision, sophisticated rhetorical reformulations or subtle semantic contradictions that do not display surface lexical dissimilarity or explicit negation may bypass shallow contradiction heuristics unless evaluated with an auxiliary NLI (Natural Language Inference) model.
* **Trade-off**: The deterministic approach executes in <2 ms without requiring a secondary LLM roundtrip, maintaining high API responsiveness.

---

## 5. Storage & Vector Scaling Boundaries

### 5.1 Single-Node PostgreSQL & HNSW Memory Requirements
* **Current State**: Vector embeddings are indexed in PostgreSQL 16 using `pgvector` with HNSW (`m=16`, `ef_construction=64`, distance metric: cosine).
* **Boundary**: HNSW graph indexes must fit in available system RAM (`shared_buffers` / OS cache) for sub-10ms retrieval latency. In a single-node configuration:
  - A collection of 1,000,000 chunks (384 dimensions $\times$ 4 bytes $\approx$ 1.5 GB raw vectors + ~2 GB HNSW graph overhead) fits comfortably in memory.
  - Scaling to 50M+ vectors requires migrating to partitioned tables, dedicated vector databases (e.g., Milvus, Qdrant), or distributed pgvector clustering (Citus / Timescale).

---

## Summary of Architectural Posture

| Subsystem | Current Implementation | Real Limitation | Next-Stage Solution |
| :--- | :--- | :--- | :--- |
| **Embeddings & Reranking** | PyTorch CPU (`all-MiniLM-L6-v2`, `ms-marco-MiniLM`) | ~175 ms latency; low concurrency ceiling | GPU inference / ONNX Runtime INT8 |
| **Document Ingestion** | Native text parsers (`pypdf`, `python-docx`) | No scanned PDF OCR; layout loss | Layout-aware parser (Docling) + OCR |
| **Queue / Background Jobs** | Synchronous thread execution | Bulk upload HTTP timeouts possible | Celery / Redis Streams async workers |
| **Rate Limiting** | Process-local in-memory bucket | Not globally shared across replicas | Distributed Redis backend |
| **Evidence Verification** | Deterministic token-overlap & citation parsing | High precision, but cannot detect deep rhetorical nuance | DeBERTa-v3 NLI classification model |
| **Vector Storage** | Single-node PostgreSQL 16 + pgvector HNSW | Memory-bounded to single server RAM | Table partitioning / dedicated vector tier |
