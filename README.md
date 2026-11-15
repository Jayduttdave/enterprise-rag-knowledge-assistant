# Enterprise RAG Knowledge Assistant

> Production-grade Enterprise Retrieval-Augmented Generation (RAG) platform featuring Hybrid Retrieval (pgvector + PostgreSQL full-text search), Reciprocal Rank Fusion (RRF), Cross-Encoder Reranking, Grounded LLM Generation, Claim-Level Evidence Verification, and Real-Time System Observability.

[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111%2B-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-14.2%20App%20Router-000000.svg?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791.svg?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Pytest](https://img.shields.io/badge/Pytest-342%20Passing-brightgreen.svg?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Vitest](https://img.shields.io/badge/Vitest-23%20Passing-green.svg?logo=vitest&logoColor=white)](https://vitest.dev/)
[![Docker](https://img.shields.io/badge/Docker-Production%20Multi--Stage-2496ED.svg?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

---

## 1. Executive Summary & Core Value Proposition

Standard LLM enterprise question-answering systems suffer from three critical flaws:
1. **Hallucination & Fabricated Evidence**: LLMs generate plausible-sounding but completely unsupported compliance requirements, technical numbers, and policies.
2. **Dense Vector Blindspots**: Vector search alone fails on exact product codes, acronyms, and rare technical tokens, while sparse lexical search fails on conceptual semantic queries.
3. **Black-Box Pipeline Execution**: Engineering and security teams lack visibility into stage latencies (retrieval vs. reranker vs. generation), citation validity rates, and model refusal rates.

The **Enterprise RAG Knowledge Assistant** eliminates these vulnerabilities through an audited, multi-stage RAG architecture:

- **Two-Stage Hybrid Retrieval**: Evaluates dense embeddings (`pgvector` with HNSW cosine distance indexing) alongside sparse lexical search (PostgreSQL `tsvector` with GIN indexing) fused via **Reciprocal Rank Fusion (RRF)**.
- **Cross-Encoder Precision Reranking**: Re-evaluates top hybrid candidate chunks using `cross-encoder/ms-marco-MiniLM-L-6-v2` with full token-level cross-attention.
- **Evidence-First Grounding & Refusals**: Strict prompt engineering and automated refusal short-circuits—if retrieved evidence is insufficient, the system refuses rather than hallucinating.
- **Claim-Level Evidence Verification**: Automatically parses inline citations (`[1]`, `[2]`), extracts atomic claims, performs Natural Language Inference (NLI) validation against source excerpts, and detects temporal/document contradictions.
- **Production Observability & Metrics**: In-memory metrics engine exposing Prometheus text format (`GET /metrics`), bounded request trace buffer (max 100 items), and a live operational dashboard at `/observability`.
- **Zero Log Vector Leakage**: `SafeLogRedactor` sanitizes all log outputs, scrubbing raw float vectors, API keys, and authorization tokens.

---

## 2. System Architecture

```text
                                  CLIENT / BROWSER
                                         │
                         ┌───────────────┴───────────────┐
                         ▼                               ▼
               Next.js 14 Web Frontend          FastAPI REST Backend
               - AI Assistant (Grounded Q&A)    - RequestContext (X-Request-ID)
               - Search Lab (4-Way Compare)     - Security Headers & Rate Limit
               - Evidence & Citation Explorer   - SafeLogRedactor
               - RAG Evaluation Benchmark       - Prometheus Metrics Registry
               - Observability Dashboard        - Bounded Trace Buffer
                         │                               │
                         └───────────────┬───────────────┘
                                         ▼
                     ┌───────────────────────────────────────┐
                     │         RAG PIPELINE STAGES           │
                     │                                       │
                     │  1. Hybrid Retrieval (Vector + tsvector)
                     │  2. Reciprocal Rank Fusion (k=60)     │
                     │  3. Cross-Encoder Reranking (top-5)   │
                     │  4. Context Assembly & Budgeting      │
                     │  5. Grounded LLM Generation           │
                     │  6. NLI Claim & Citation Verification │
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

---

## 3. Technology Stack

| Layer | Technologies & Models |
| :--- | :--- |
| **Backend API** | Python 3.12, FastAPI, Pydantic v2, Uvicorn (ASGI), SQLAlchemy 2.0 (Asyncio) |
| **Database & Search** | PostgreSQL 16, `pgvector`, HNSW Indexing (`vector_cosine_ops`), GIN Indexing (`tsvector`) |
| **Embedding Engine** | `sentence-transformers` (`all-MiniLM-L6-v2`, 384 dimensions, normalized) |
| **Reranking Engine** | `cross-encoder/ms-marco-MiniLM-L-6-v2` (Batched inference, CPU-optimized) |
| **LLM Orchestration** | Provider abstraction supporting local Ollama (`llama3:8b`), OpenAI (`gpt-4o-mini`), and Azure OpenAI |
| **Frontend UI** | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, TanStack React Query, Lucide Icons |
| **Testing & QA** | Pytest (342 tests), Vitest (23 tests), Playwright E2E suite, Coverage tracking |
| **Observability** | In-memory atomic registry (Counters, Gauges, Histograms with P50/P90/P95/P99), Prometheus 2.51 |
| **DevOps & Cloud** | Multi-stage Docker, Docker Compose, Alembic Migrations, GitHub Actions CI/CD |

---

## 4. Key Capabilities & Product Features

### 1. Grounded AI Assistant (`/assistant`)
- Generates answers strictly grounded in retrieved evidence with bracketed inline citations (`[1]`, `[2]`).
- Clicking any citation badge opens an interactive **Evidence Inspector Drawer** highlighting the exact source document, page number, chunk index, and authentic excerpt.
- Automatically flags factual contradictions when retrieved documents contain conflicting mandates.

### 2. Search Lab Playground (`/search`)
- Real-time side-by-side comparison across all 4 retrieval strategies:
  1. **Sparse Lexical** (PostgreSQL `tsvector` + GIN)
  2. **Dense Semantic** (pgvector + HNSW)
  3. **Hybrid Search** (Reciprocal Rank Fusion, $k=60$)
  4. **Hybrid + Cross-Encoder Reranking**
- Displays chunk scores, ranks, and provenance tags.

### 3. Evidence & Citation Verification (`/evidence`)
- Deconstructs generated answers into atomic claims.
- Evaluates claim verification status: `SUPPORTED`, `UNSUPPORTED`, `CONTRADICTED`.
- Calculates deterministic citation coverage and validity metrics.

### 4. RAG Quality Evaluation Dashboard (`/evaluation`)
- Empirical benchmark dataset with 24 regression scenarios.
- Measures Recall@K, Hit Rate, MRR, NDCG@K, Faithfulness, and P95 latency across all 4 retrieval strategies.

### 5. System Observability & Monitoring (`/observability`)
- Live system telemetry cards: traffic volume, error rate, end-to-end latency percentiles (P50, P90, P95, P99), database ping.
- Granular 5-stage latency waterfall (Retrieval, Reranking, Context Assembly, Generation, Verification).
- Bounded Request Trace Ring Buffer (max 100 requests) with filterable search and full timeline drawer.
- Explicit visual badging distinguishing `LIVE SYSTEM DATA` from `DEMO / FALLBACK DATA`.

---

## 5. Local Quickstart (Docker Compose)

### Prerequisites
- Docker & Docker Compose
- 4 GB RAM available for container processes

### Launch Full Production Stack
```bash
# 1. Clone repository
git clone https://github.com/your-org/enterprise-rag-assistant.git
cd enterprise-rag-assistant

# 2. Configure environment
cp .env.example .env

# 3. Start PostgreSQL 16 + pgvector, FastAPI Backend, Next.js Frontend, and Prometheus
docker compose -f docker-compose.prod.yml up -d --build
```

### Access Services:
- **Frontend Web UI**: [http://localhost:3000](http://localhost:3000)
- **FastAPI OpenAPI Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Prometheus Scraper**: [http://localhost:9090](http://localhost:9090)
- **Health Check Probe**: `curl http://localhost:8000/health`
- **Prometheus Metrics**: `curl http://localhost:8000/metrics`

---

## 6. Seed Enterprise Demo Corpus

The project includes an automated seeder that populates the database with a fictional enterprise corpus for **Northstar Technologies** (Company Overview, Security Policy, Data Retention, Infrastructure, and Disaster Recovery):

```bash
# Run seeder inside container or locally:
python scripts/seed_production_corpus.py
```

---

## 7. Cloud Deployment Runbook

Comprehensive cloud deployment documentation is available in [`docs/deployment.md`](docs/deployment.md).

### High-Level Deployment Path:
1. **Database**: Provision PostgreSQL 16 with `pgvector` on **Supabase** or **Neon**. Run `alembic upgrade head`.
2. **Backend**: Deploy container to **Render**, **Railway**, or **AWS App Runner** using the root `Dockerfile`. Set `DATABASE_URL` and `CORS_ORIGINS`.
3. **Frontend**: Deploy `frontend/` directory to **Vercel**. Set `NEXT_PUBLIC_API_URL` pointing to backend API.
4. **Smoke Testing**: Execute automated production smoke tests:
   ```bash
   python scripts/production_smoke_test.py --api-url "https://api.yourdomain.com" --frontend-url "https://rag.yourdomain.com"
   ```

---

## 8. Automated Test Pyramid

The repository enforces complete end-to-end test coverage across every architectural tier:

```bash
# 1. Run all 342 backend unit, integration, and E2E tests
pytest -v

# 2. Run frontend component & page unit tests (Vitest)
npm --prefix frontend test

# 3. Verify production frontend build
npm --prefix frontend run build

# 4. Verify database compatibility
python scripts/verify_production_db.py
```

- **Backend Pytest**: **342 / 342 passed** (57.2s)
- **Frontend Vitest**: **23 / 23 passed** (11.2s)
- **Playwright E2E**: 9 spec suites covering Recruiter Journey, Search Lab, Evidence, Evaluation, and Observability.

---

## 9. Implementation Roadmap

- [x] **Phase 0**: Architecture, ADRs & Planning (`docs/architecture.md`, `docs/engineering-decisions.md`)
- [x] **Phase 1**: Backend Foundation, PostgreSQL + pgvector, Health Probes & Docker
- [x] **Phase 2**: Document Ingestion Pipeline (PDF, DOCX, TXT Parsing, Chunking & Deduplication)
- [x] **Phase 3**: Embedding Engine (Sentence-Transformers 384-d, Batched Inference & HNSW Indexing)
- [x] **Phase 4**: Dense Semantic Vector Retrieval (Cosine Distance `<=>`, Thresholding & Top-K)
- [x] **Phase 5**: Sparse Lexical Retrieval (PostgreSQL `tsvector`, GIN Indexing & `websearch_to_tsquery`)
- [x] **Phase 6**: Hybrid Retrieval & Reciprocal Rank Fusion (RRF $k=60$, Provenance Tracking)
- [x] **Phase 7**: Cross-Encoder Precision Reranking (`ms-marco-MiniLM-L-6-v2`, Async Batched Scoring)
- [x] **Phase 8**: Grounded LLM Generation (Strict Grounding Prompt, Provider Abstraction & Refusals)
- [x] **Phase 9**: Citation & Evidence Verification (Claim Extraction, NLI Validation & Contradiction Detection)
- [x] **Phase 10**: RAG Evaluation Framework (Recall@K, MRR, NDCG@K, Faithfulness & Strategy Ablation)
- [x] **Phase 11**: Production REST API Layer (RFC 7807 Errors, Sliding Rate Limiting, OWASP Security Headers)
- [x] **Phase 12**: Premium Enterprise Frontend (Next.js 14, Dark/Light Theme, Evidence Inspector, Search Lab)
- [x] **Phase 13**: End-to-End System Validation (Testing Pyramid, 356 Tests, Security Regression & Benchmarks)
- [x] **Phase 14**: Observability & Monitoring (SafeLogRedactor, Prometheus Exposition, Bounded Trace Buffer)
- [x] **Phase 15**: Cloud Deployment & Live Production (Docker Multi-Stage, Production Compose, CI/CD, Smoke Tests)
- [ ] **Phase 16**: Security & Hardening Pass
- [ ] **Phase 17**: Recruiter Portfolio Presentation
- [ ] **Phase 18**: Final Production Audit

---

## 10. License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) for details.
