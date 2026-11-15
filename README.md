# Enterprise RAG Knowledge Assistant

> **Production-grade Retrieval-Augmented Generation (RAG) platform featuring Hybrid Precision Retrieval (pgvector HNSW + PostgreSQL Full-Text Search), Reciprocal Rank Fusion (RRF), Cross-Encoder Reranking, Grounded LLM Generation, Deterministic Citation Verification, and Real-Time Telemetry.**

[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111%2B-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-14.2%20App%20Router-000000.svg?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791.svg?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Pytest](https://img.shields.io/badge/Pytest-442%20Passing-brightgreen.svg?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Security Tests](https://img.shields.io/badge/Security-100%20Passing-success.svg?logo=shield&logoColor=white)](tests/security/)
[![Vitest](https://img.shields.io/badge/Vitest-23%20Passing-green.svg?logo=vitest&logoColor=white)](https://vitest.dev/)
[![Docker](https://img.shields.io/badge/Docker-Production%20Multi--Stage-2496ED.svg?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

---

## 1. Executive Summary & Value Proposition

Enterprise adoption of Retrieval-Augmented Generation (RAG) routinely stumbles over three fundamental engineering failures:
1. **Search Blindness**: Naive vector similarity searches miss critical exact identifiers, error codes, SKUs, and domain-specific acronyms, while pure keyword search fails on semantic nuance.
2. **Hallucinated Citations**: Generative models frequently fabricate source attributions, reference non-existent document chunks, or generate claims contradicting the retrieved evidence.
3. **Unmeasured Pipeline "Vibes"**: Teams tweak prompts and chunk sizes blindly without empirical regression benchmarks to verify whether changes actually improve retrieval accuracy.

The **Enterprise RAG Knowledge Assistant** addresses these challenges through an audited, multi-tier architecture built on solid database and retrieval engineering:

* **Unified Database Engine**: Combines 384-dimensional dense vectors (`pgvector` HNSW) with native full-text search (`tsvector` + GIN) inside a single PostgreSQL 16 engine, eliminating dual-write sync failures.
* **Reciprocal Rank Fusion ($k=60$) & Cross-Encoder Reranking**: Disparate score distributions are merged positionally via RRF, followed by full cross-attention reranking (`ms-marco-MiniLM-L-6-v2`) that places optimal evidence in rank #1.
* **Deterministic Claim-Level Verification**: Answers are validated against retrieved source bounds in <2 ms on CPU, flagging phantom citations, measuring token overlap, and detecting contradictions without expensive secondary LLM calls.
* **Offline 24-Case Evaluation Suite**: Built-in regression harness measuring Recall@K, Hit Rate, MRR, and NDCG@K across all retrieval configurations.
* **Hardened Production Engineering**: Non-root multi-stage Docker containers, JWT Bearer RBAC, automated PII redaction, Prometheus metrics, OpenTelemetry distributed tracing, and 100 dedicated security tests.

---

## 2. System Architecture

```
                                      CLIENT / BROWSER
                                             │
                             ┌───────────────┴───────────────┐
                             ▼                               ▼
                   Next.js 14 Web Frontend          FastAPI REST Backend
                   - AI Assistant (Grounded Q&A)    - RequestContext (X-Request-ID)
                   - Search Lab (4-Way Compare)     - Security Headers & Rate Limit
                   - Evidence & Citation Explorer   - PII Redaction & JWT Auth
                   - RAG Evaluation Benchmark       - Prometheus Metrics Registry
                   - Observability Dashboard        - OpenTelemetry Trace Buffer
                             │                               │
                             └───────────────┬───────────────┘
                                             ▼
                         ┌───────────────────────────────────────┐
                         │         RAG PIPELINE STAGES           │
                         │                                       │
                         │  1. Hybrid Retrieval (Vector + FTS)   │
                         │  2. Reciprocal Rank Fusion (k=60)     │
                         │  3. Cross-Encoder Reranking (top-5)   │
                         │  4. Context Assembly & Token Budget   │
                         │  5. Grounded LLM Generation           │
                         │  6. Deterministic Claim Verification  │
                         └───────────────────┬───────────────────┘
                                             │
                        ┌────────────────────┼────────────────────┐
                        ▼                    ▼                    ▼
           ┌────────────────────────┐ ┌──────────────┐ ┌────────────────────┐
           │ PostgreSQL 16+pgvector │ │ LLM Provider │ │ Prometheus Scraper │
           │ - HNSW Vector Index    │ │ - Ollama     │ │ - Port 9090        │
           │ - GIN tsvector Index   │ │ - OpenAI     │ │ - /metrics target  │
           │ - Relational Metadata  │ │ - Azure      │ │                    │
           └────────────────────────┘ └──────────────┘ └────────────────────┘
```

*Detailed architectural diagrams:*
- **[System Architecture Diagram (SVG)](docs/architecture/system-architecture.svg)**
- **[17-Step End-to-End Data Flow (SVG)](docs/architecture/data-flow.svg)**
- **[Retrieval Architecture Deep Dive](docs/architecture/retrieval.md)**
- **[Grounded RAG & Verification Architecture](docs/architecture/rag-pipeline.md)**
- **[Architecture Decision Records (ADRs)](docs/architecture/decisions.md)**

---

## 3. Technology Stack

| Layer | Component | Technologies & Models |
| :--- | :--- | :--- |
| **Frontend** | Application Router | Next.js 14.2, React 18, TypeScript, Tailwind CSS, Lucide Icons |
| **Backend** | API Gateway | Python 3.11/3.12, FastAPI, Pydantic v2, Uvicorn, SQLAlchemy 2.0 (Asyncio) |
| **Database** | Relational + Vector | PostgreSQL 16, `pgvector`, HNSW Index (`vector_cosine_ops`), GIN Index (`tsvector`) |
| **Embeddings** | Dense Semantic | `sentence-transformers/all-MiniLM-L6-v2` (384-dimensional, normalized) |
| **Lexical Search** | Sparse Keywords | Native PostgreSQL FTS (`websearch_to_tsquery('english', ...)`, `ts_rank_cd`) |
| **Fusion & Rank** | Rank Optimization | Reciprocal Rank Fusion ($k=60$), `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| **Inference** | Generative Synthesis | Provider abstraction: Local Ollama (`llama3.2`), OpenAI API, Azure OpenAI |
| **Testing** | Verification Suites | Pytest (442 tests including 100 security tests), Vitest (23 tests) |
| **Telemetry** | Observability | Prometheus Client, OpenTelemetry Tracing, Structured PII-Redacted Logs |
| **Operations** | Cloud & Containers | Multi-stage Docker, Docker Compose, Non-root execution (`appuser`), GitHub Actions |

---

## 4. Key Engineering Capabilities

### 1. Hybrid Precision Retrieval Engine
* **Dense Semantic Vector Search**: `pgvector` HNSW index with `m=16` and `ef_construction=64`. Cosine distance calculation over 384-dimensional unit-normalized embeddings.
* **Sparse Lexical Search**: Native PostgreSQL full-text search with a GIN index on `tsvector` columns. Scored via `ts_rank_cd` (Cover Density).
* **Reciprocal Rank Fusion (RRF)**: Merges disparate score distributions into a calibrated candidate pool of 15 chunks using standard smoothing ($k=60$).
* **Cross-Encoder Reranking**: Re-evaluates top candidate pairs with `ms-marco-MiniLM-L-6-v2` using full cross-attention across all tokens simultaneously.

### 2. Grounded Generation & Evidence Verification
* **Prompt Isolation**: Retrieved context is strictly wrapped in `<untrusted_retrieved_evidence>` XML tags to neutralize indirect prompt injection.
* **Zero-Evidence Refusal**: Automatically halts the pipeline when retrieval scores fail to meet minimum relevance thresholds, preventing hallucinated answers and saving LLM compute.
* **Deterministic Verification (`/api/v1/ask/verified`)**: Parses citations (`[S1]`, `[S2]`), validates reference bounds against retrieved chunk indexes, extracts claim spans, and computes token overlap/contradiction heuristics in <2 ms on CPU.

### 3. Empirical Evaluation & Ablation Benchmarks
* Versioned 24-case golden evaluation dataset (`rag_eval_v1.jsonl`).
* Automated metrics calculation: **Recall@K**, **Hit Rate**, **MRR**, and **NDCG@K**.
* Direct side-by-side strategy ablation across Sparse Lexical, Dense Vector, Hybrid RRF, and Hybrid + Reranking.

### 4. Enterprise Security & Hardening
* **100 Dedicated Security Tests**: Comprehensive coverage in `tests/security/` testing JWT tampering, SQL injection, path traversal, rate limiting, and prompt injection defense.
* **PII Redaction Engine**: Masks SSNs, email addresses, credit cards, and phone numbers before output reaches logs or traces.
* **Container Security**: Hardened multi-stage Docker builds running under unprivileged user `appuser` (UID 10001), dropped Linux capabilities (`cap_drop: ALL`), and read-only root filesystems.

---

## 5. Evaluation Benchmarks & Ablation Study

Evaluated against the versioned 24-case enterprise benchmark suite (`rag_eval_v1.jsonl`):

| Retrieval Strategy | Hit Rate | Recall@5 | MRR | NDCG@5 | Latency (Mean) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Sparse Lexical** (PostgreSQL GIN) | 0.7917 | 0.3646 | 0.7917 | 0.4601 | **4.09 ms** |
| **Dense Semantic** (pgvector HNSW) | 0.8750 | 0.3993 | 0.8542 | 0.4980 | 26.28 ms |
| **Hybrid (RRF $k=60$)** | 0.8750 | 0.3993 | 0.8333 | 0.4885 | 25.46 ms |
| **Hybrid + Cross-Encoder Reranked** | **0.8750** | **0.3993** | **0.8750** | **0.5052** | 175.93 ms |

*Measurements taken under containerized execution on host CPU. Sample size: 24 test cases.*  
*Detailed analysis available in [Final Evaluation Report](docs/evaluation/final-evaluation-report.md) and [Performance Report](docs/evaluation/performance.md).*

---

## 6. Project Directory Tree

```
ENTERPRISE RAG KNOWLEDGE ASSISTANT/
├── app/                              # FastAPI REST API Backend
│   ├── api/v1/                       # Versioned REST endpoints (ask, search, documents, etc.)
│   ├── core/                         # Configuration, security, logging, telemetry
│   ├── db/                           # SQLAlchemy async models, session management
│   ├── evaluation/                   # RAG evaluation harness & metrics calculators
│   ├── models/                       # Pydantic request/response schemas
│   └── services/                     # Ingestion, chunking, vector, lexical, RRF, reranker
├── docs/                             # Comprehensive System Documentation
│   ├── architecture/                 # Architecture guides, SVG diagrams, ADRs
│   ├── evaluation/                   # Empirical evaluation & latency benchmark reports
│   ├── security/                     # Security model, threat model, test matrices
│   ├── screenshots/                  # UI workspace catalog & architecture guide
│   ├── configuration.md              # Environment variables & production configuration
│   ├── demo-script.md                # 3-5 minute evaluator walkthrough script
│   ├── future-roadmap.md             # Prioritized engineering roadmap
│   ├── interview-preparation.md      # Architecture defense & 30 technical interview Q&As
│   ├── limitations.md                # Technical constraints & hardware bottlenecks
│   ├── portfolio-case-study.md       # High-impact engineering portfolio case study
│   └── final-project-scorecard.md    # 15-dimension engineering scorecard
├── frontend/                         # Next.js 14 TypeScript Web Application
│   ├── src/app/                      # App router pages (assistant, search, evaluation, etc.)
│   ├── src/components/               # UI components, verification drawers, charts
│   └── tests/                        # Vitest component & unit tests
├── scripts/                          # Utility scripts (seeder, verification, smoke tests)
├── tests/                            # Pytest Test Pyramid
│   ├── security/                     # 100 dedicated security & regression tests
│   ├── test_e2e.py                   # Full-lifecycle end-to-end integration tests
│   └── test_*.py                     # Unit & integration test suites
├── docker-compose.prod.yml           # Production Docker Compose orchestration
├── Dockerfile                        # Multi-stage production backend Dockerfile
└── README.md                         # Master documentation & portfolio landing
```

---

## 7. Quickstart Guide

### Option A: Complete Stack via Docker Compose (Recommended)

```bash
# 1. Clone repository
git clone https://github.com/your-org/enterprise-rag-assistant.git
cd enterprise-rag-assistant

# 2. Configure environment
cp .env.example .env

# 3. Launch PostgreSQL 16 + pgvector, Backend, Frontend, and Prometheus
docker compose -f docker-compose.prod.yml up -d --build
```

Access services:
* **Frontend Web Application**: [http://localhost:3000](http://localhost:3000)
* **FastAPI Swagger / OpenAPI**: [http://localhost:8000/docs](http://localhost:8000/docs)
* **Prometheus Metrics**: `curl http://localhost:8000/metrics`
* **Health Check Probe**: `curl http://localhost:8000/health`

### Option B: Local Bare-Metal Development

```bash
# Backend Setup
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Frontend Setup
cd frontend
npm install
npm run dev  # Running at http://localhost:3000
```

*Note: In local offline mode without active PostgreSQL or Ollama instances, the frontend automatically activates **Deterministic Demo Mode**, populated with pre-computed evaluation fixtures and search results.*

---

## 8. Verification & Quality Gates

The repository enforces complete test coverage across backend, frontend, and security:

```bash
# 1. Run all 442 backend unit, integration, and security tests
pytest

# 2. Run the 100 dedicated security tests
pytest tests/security/

# 3. Run frontend component & unit tests (Vitest)
npm --prefix frontend test

# 4. Verify frontend TypeScript type safety
cd frontend && npx tsc --noEmit

# 5. Verify Next.js production build
npm --prefix frontend run build
```

**Quality Status**:
- **Backend Tests**: `442 passed`, 2 deselected in ~44s
- **Security Tests**: `100 passed`
- **Frontend Tests**: `23 passed` in ~11s
- **TypeScript Errors**: `0`
- **Frontend Production Build**: `12/12 routes static/dynamic verified`

---

## 9. Comprehensive Documentation Index

| Documentation Guide | Primary Topic & Purpose |
| :--- | :--- |
| **[Portfolio Case Study](docs/portfolio-case-study.md)** | High-impact engineering story, architecture deep dive, and technical takeaways |
| **[Interview Preparation](docs/interview-preparation.md)** | Elevator pitches, architecture defense, and 30 deep technical interview Q&As |
| **[Final Project Scorecard](docs/final-project-scorecard.md)** | 15-dimension engineering scorecard (`COMPLETE`, `PARTIAL`, `LIMITED`) |
| **[Live Demo Script](docs/demo-script.md)** | Step-by-step 3–5 minute live recruiter/evaluator walkthrough |
| **[Retrieval Architecture](docs/architecture/retrieval.md)** | Mathematical foundations of dense HNSW, sparse FTS, RRF, and cross-encoders |
| **[RAG Pipeline Architecture](docs/architecture/rag-pipeline.md)** | Prompt assembly, token budgeting, and claim-level verification mechanics |
| **[Architecture Decision Records](docs/architecture/decisions.md)** | 13 detailed ADRs explaining context, trade-offs, and alternatives |
| **[Final Evaluation Report](docs/evaluation/final-evaluation-report.md)** | Empirical 24-case benchmark metrics, ablation tables, and analysis |
| **[Performance & Latency](docs/evaluation/performance.md)** | Detailed latency percentiles, stage breakdowns, and profiling disclaimers |
| **[Security Model & Audits](docs/security/README.md)** | Threat model, defense mechanisms, and 100-test security regression matrix |
| **[Configuration Reference](docs/configuration.md)** | Complete environment variable documentation with production sample |
| **[System Limitations](docs/limitations.md)** | Honest analysis of CPU bottlenecks, parser boundaries, and state locality |
| **[Future Roadmap](docs/future-roadmap.md)** | Prioritized architectural milestones (ONNX quantization, Redis, OCR) |
| **[UI Workspace Catalog](docs/screenshots/README.md)** | Overview of the 8 frontend views and standalone Demo Mode |

---

## 10. License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) for details.
