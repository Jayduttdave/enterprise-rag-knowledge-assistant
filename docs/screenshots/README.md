# User Interface Catalog & Workspace Architecture

This directory serves as the visual catalog and architectural guide for the **Enterprise RAG Knowledge Assistant** web application. 

The frontend is built with **Next.js 14**, **TypeScript**, and **Tailwind CSS**, designed with an enterprise dark-mode aesthetic, deterministic state handling, and dedicated exploratory tooling for engineering inspection.

---

## Workspace Navigation & View Catalog

```
Web Application Views
├── 1. Knowledge Assistant (/)
│   └── Conversational synthesis, inline citation badges [S1], and Verification Drawer
├── 2. Precision Search Lab (/search)
│   └── Side-by-side retrieval comparison: Lexical vs. Vector vs. Hybrid vs. Reranked
├── 3. Evidence Explorer (/evidence)
│   └── Deep inspection of retrieved chunks, cosine distances, and token overlaps
├── 4. Knowledge Management (/knowledge)
│   └── Document upload, SHA-256 deduplication, chunk inspection, and index status
├── 5. Evaluation Dashboard (/evaluation)
│   └── Real-time ablation tables, Recall@K, Hit Rate, MRR, and NDCG@5 charts
├── 6. Observability & Traces (/observability)
│   └── OpenTelemetry span waterfalls, latency breakdowns, and system health
├── 7. Architecture Overview (/overview)
│   └── Interactive component diagrams, data flows, and active configurations
└── 8. Settings & Access (/settings)
    └── Authentication credentials, API keys, rate limits, and environment modes
```

---

## Detailed View Specifications

### 1. Knowledge Assistant (`/`)
* **Purpose**: Primary conversational interface for grounded question-answering.
* **Key Features**:
  - Grounded text streaming with interactive citation badges (`[S1]`, `[S2]`).
  - Slide-out **Verification Drawer** displaying claim-level evidence verification status, source chunk excerpts, token overlap scores, and contradiction checks.
  - Zero-evidence indicator notifying users when questions fall outside the knowledge base.

### 2. Precision Search Lab (`/search`)
* **Purpose**: Developer and evaluator workbench to inspect retrieval mechanics without invoking LLM synthesis.
* **Key Features**:
  - Four-way retrieval toggle: **Sparse Lexical** (PostgreSQL FTS), **Dense Vector** (`pgvector` HNSW), **Hybrid** (RRF $k=60$), and **Hybrid + Cross-Encoder Reranked**.
  - Side-by-side candidate comparison showing raw rankings, cosine distances, cover density scores, and cross-attention scores.
  - Latency meter displaying execution time per retrieval stage.

### 3. Evidence Explorer (`/evidence`)
* **Purpose**: Detailed diagnostic workbench for evaluating retrieved chunk quality.
* **Key Features**:
  - Chunk metadata viewer (document title, page number, character offset, chunk hash).
  - Highlighting of query keyword matches and semantic attention spans.
  - Raw JSON inspector for API request/response payloads.

### 4. Knowledge Management (`/knowledge`)
* **Purpose**: Ingestion management for enterprise documentation.
* **Key Features**:
  - Drag-and-drop document uploader supporting PDF, DOCX, Markdown, and TXT.
  - Ingestion progress indicators displaying parsing, recursive chunking, and embedding generation stages.
  - Document catalog table with SHA-256 deduplication indicators and chunk count counters.

### 5. Evaluation Dashboard (`/evaluation`)
* **Purpose**: Visual presentation of empirical RAG benchmark results.
* **Key Features**:
  - Metric cards for **Recall@5**, **Hit Rate**, **MRR**, and **NDCG@5**.
  - Comparative ablation table showing exact performance differences across retrieval strategies.
  - Detailed query breakdown table across all 24 cases in the versioned test suite (`rag_eval_v1.jsonl`).

### 6. Observability & Traces (`/observability`)
* **Purpose**: System health monitoring and distributed trace inspection.
* **Key Features**:
  - Real-time Prometheus metric charts (HTTP QPS, P50/P95 latency, error rates).
  - OpenTelemetry trace waterfall displaying parent request spans and child spans (`db_query`, `embedding_inference`, `cross_encoder_rerank`, `llm_generate`).
  - Structured audit log feed with automatic PII masking.

### 7. Architecture Overview (`/overview`)
* **Purpose**: Interactive technical documentation embedded directly in the application.
* **Key Features**:
  - Visual system architecture diagrams and 17-step data flow diagrams.
  - Active configuration inspector showing current embedding model, index parameters, and reranker settings.

### 8. System Settings (`/settings`)
* **Purpose**: Configuration management and session control.
* **Key Features**:
  - API endpoint selectors (Local backend vs. Mock Demo Mode).
  - JWT authentication credential management and RBAC role switcher (`user` vs `admin`).
  - LLM provider configuration (Local Ollama vs. OpenAI/Azure).

---

## Standalone Demo Mode

To allow immediate evaluation by recruiters, engineering managers, and reviewers who do not have local PostgreSQL or Ollama instances running, the frontend incorporates a **Deterministic Demo Mode**:
- Enabled automatically when the backend API is unreachable or via the environment variable `NEXT_PUBLIC_DEMO_MODE=true`.
- Populated with realistic enterprise policy documents, pre-computed vector/lexical search results, grounded answers with interactive citations, and empirical evaluation benchmark figures.
- Guarantees a seamless, zero-friction evaluator experience on any machine.
