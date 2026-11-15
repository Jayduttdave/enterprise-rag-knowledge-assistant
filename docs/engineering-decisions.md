# Architecture & Engineering Decision Records (ADRs)

This document records the foundational engineering decisions made in architecting the **Enterprise RAG Knowledge Assistant**. Each decision outlines the context, evaluated alternatives, chosen path, and technical rationale.

---

## ADR 001: Unified Database Architecture (PostgreSQL + pgvector)

### Context
A production RAG application requires:
1. Relational tables for document metadata, ingestion state, user sessions, audit logs, and evaluation metrics.
2. Inverted index storage for lexical full-text search (PostgreSQL FTS / `tsvector`).
3. High-dimensional vector storage and approximate nearest neighbor (ANN) indexing for semantic embeddings.

### Alternatives Considered
- **Option A: Split Architecture (PostgreSQL for metadata + Pinecone / Qdrant for vectors)**
  - *Pros*: Specialized vector database optimizations.
  - *Cons*: Dual-database complexity, two-phase commits (distributed transactions), potential synchronization drift (a document deleted in PostgreSQL might remain in Pinecone on failure), increased cloud infrastructure costs, dual backup/restore procedures.
- **Option B: Unified PostgreSQL with `pgvector`**
  - *Pros*: Single datastore, ACID transactions across document records and chunk vectors, unified backups, zero network hops between relational joins and vector comparisons, integrated `tsvector` full-text search, native availability on Azure Database for PostgreSQL Flexible Server, AWS Aurora, and Google Cloud SQL.
  - *Cons*: Vector indexing speed at extreme multi-million scales requires tuning of HNSW parameters (`m`, `ef_construction`).

### Decision
**Adopt Option B: PostgreSQL 16 with `pgvector`**.
For an enterprise knowledge assistant indexing tens of thousands to hundreds of thousands of chunks, PostgreSQL provides unmatched operational simplicity, transactional consistency, and enterprise auditability.

---

## ADR 002: Retrieval Strategy (Hybrid Search via Reciprocal Rank Fusion)

### Context
Dense vector search (semantic retrieval) excels at matching concepts, synonyms, and paraphrased queries. However, it frequently fails on:
- Specific product codes (e.g., `SKU-4920X`, `RFC-7231`)
- Rare names, technical acronyms, or specific error codes (e.g., `ERR_CONN_REFUSED`)
- Exact keyword matches where semantic similarity produces diffuse scores

### Alternatives Considered
- **Option A: Pure Dense Vector Search**
  - *Cons*: Fails exact keyword recall; prone to semantic drift.
- **Option B: Pure Lexical Search (PostgreSQL Full-Text / Sparse Lexical Retrieval)**
  - *Cons*: Fails when users ask questions using different vocabulary than the document text (vocabulary mismatch problem).
- **Option C: Linear Weighted Score Combination ($\alpha \cdot \text{Dense} + (1-\alpha) \cdot \text{Sparse}$)**
  - *Cons*: Cosine similarity (bounded [0, 1]) and `ts_rank_cd` scores have fundamentally different distributions and scales. Normalization is brittle and sensitive to outliers.
- **Option D: Reciprocal Rank Fusion (RRF)**
  - *Formula*: $\text{RRF\_Score}(d) = \sum_{m \in M} \frac{1}{k + r_m(d)}$ where $k \approx 60$ and $r_m(d)$ is the rank of document $d$ in system $m$.
  - *Pros*: Scale-invariant; depends purely on relative rank order; battle-tested in information retrieval literature; easily merges multiple heterogeneous retrieval systems without brittle score calibration.

### Decision
**Adopt Option D: Hybrid Retrieval with Reciprocal Rank Fusion (RRF)** combining pgvector cosine distance and PostgreSQL full-text / sparse lexical retrieval.

---

## ADR 003: Cross-Encoder Reranking

### Context
First-stage retrieval (vector + sparse lexical search) operates as a **bi-encoder** architecture: queries and documents are encoded independently, and similarity is computed via dot products or token overlaps. While computationally fast ($O(1)$ query embedding followed by $O(N)$ index scan), bi-encoders lose token-to-token cross-attention between query terms and candidate sentences.

### Alternatives Considered
- **Option A: Direct Pass to LLM Context**
  - *Cons*: Irrelevant chunks fill the context window, degrading synthesis quality and increasing LLM inference costs.
- **Option B: Heuristic Filtering (Cutoff threshold on cosine similarity)**
  - *Cons*: Difficult to establish a static threshold across diverse document domains.
- **Option C: Cross-Encoder Reranking (`ms-marco-MiniLM-L-6-v2` / BGE-Reranker)**
  - *Pros*: Cross-Encoder Reranking improves candidate ordering by jointly scoring the query and retrieved passages, allowing the most relevant evidence to be prioritized before context construction. This can indirectly reduce the likelihood that highly relevant evidence is buried among less relevant passages.
  - *Configurable*: Allows reranker to be enabled or bypassed for comparative ablation studies.

### Decision
**Adopt Option C: Configurable Cross-Encoder Reranking**. Reranking will be modular and configurable so that the portfolio demonstrates a direct benchmark comparison: Vector-only vs. Keyword-only vs. Hybrid vs. Hybrid + Reranking.

---

## ADR 004: Strict LLM Provider Abstraction

### Context
Enterprise systems must avoid hardcoded vendor dependencies. An organization may develop against local models (Ollama / Llama 3) for zero data egress during development, but deploy against Azure OpenAI (`gpt-4o-mini` / `gpt-4o`) or self-hosted vLLM in production for scale.

### Alternatives Considered
- **Option A: Direct LangChain / LlamaIndex Wrappers**
  - *Cons*: Heavy abstraction layers with fast-breaking breaking changes, hidden prompt manipulation, difficult debugging, and deep dependency bloat.
- **Option B: Direct OpenAI SDK calls throughout the app**
  - *Cons*: Hard vendor lock-in; impossible to run completely offline without an internet connection or paid API key.
- **Option C: Custom Protocol-Based LLM Interface (`BaseLLMProvider`)**
  - *Pros*: Lightweight, clean, highly testable. Implementations for `OpenAICompatibleProvider`, `AzureOpenAIProvider`, and `OllamaProvider`.
  - Zero framework bloat. Full transparency into prompt construction, token counts, and error handling.

### Decision
**Adopt Option C: Custom BaseLLMProvider Interface**. The application accepts an active provider configuration via environment variables without requiring RAG pipeline modifications.

---

## ADR 005: Hallucination Prevention & "Refusal First" Prompt Engineering

### Context
In enterprise domains (HR policies, engineering specs, compliance manuals), a wrong answer is far more dangerous than an honest refusal. The assistant must never invent facts, speculate, or draw upon pre-trained general knowledge when corporate documentation does not contain the answer.

### Design Principles:
1. **Explicit Grounding Contract**: The system prompt instructs the model that its universe of facts is strictly limited to the provided numbered context chunks.
2. **Deterministic Citation Mapping**: Citations must cite specific chunk IDs and page numbers present in the retrieved set.
3. **Evidence Sufficiency Threshold**: If retrieval yields candidates whose fused relevance is below an empirically determined confidence boundary, the system short-circuits LLM generation and directly returns a structured refusal: *"The knowledge base does not contain sufficient information to answer your query."*

---

## ADR 006: Web Framework and Async Ecosystem (FastAPI + Pydantic v2 + SQLAlchemy 2.0 Async)

### Context
High concurrency in an enterprise RAG system requires non-blocking I/O during database access, embedding generation, and LLM streaming.

### Decision
- **FastAPI**: Asynchronous ASGI framework, automatic OpenAPI documentation, high developer productivity.
- **Pydantic v2**: High-performance Rust-backed data validation and serialization.
- **SQLAlchemy 2.0 with `asyncpg`**: Native asynchronous query execution, type-annotated models, robust connection pooling.
- **Alembic**: Deterministic database migration version control.

---

## ADR 007: Empirical Evaluation Framework

### Context
RAG systems cannot be improved without empirical metrics. A portfolio project must demonstrate that architectural choices were validated with measurement rather than assumption.

### Evaluation Metrics Implemented:
1. **Retrieval Quality**:
   - `Recall@K`: Did the retrieved top-$K$ candidates contain the ground-truth supporting document?
   - `MRR (Mean Reciprocal Rank)`: Where in the ranking did the first relevant chunk appear?
2. **Generation Quality**:
   - `Faithfulness / Groundedness`: What percentage of claims in the generated response can be directly inferred from the cited chunks?
   - `Answer Relevance`: How well does the answer address the user query without irrelevant fluff?
   - `Citation Precision`: Are all cited sources genuinely supportive of their preceding sentences?
3. **Operational Metrics**:
   - Ingestion throughput (pages/sec)
   - Search latency (ms) decomposed into dense, sparse, fusion, and reranking stages
   - LLM Time-to-First-Token (TTFT) and total generation time

