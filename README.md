# Enterprise RAG Knowledge Assistant

> Production-grade Enterprise Retrieval-Augmented Generation (RAG) platform with hybrid search, reciprocal rank fusion, cross-encoder reranking, and grounded citation verification.

[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791.svg)](https://github.com/pgvector/pgvector)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

---

## 1. Overview & Business Problem

In enterprise environments (engineering documentation, internal compliance, corporate policies, standard operating procedures), standard LLM interfaces suffer from critical vulnerabilities:
1. **Hallucination Risk**: Generating convincing but false policies or specifications.
2. **Lack of Verifiable Citations**: Inability to point auditors and employees to specific document pages and excerpts.
3. **Retrieval Blindspots**: Vector search alone fails on exact product codes, acronyms, and technical identifiers; lexical search alone fails on semantic synonyms.

The **Enterprise RAG Knowledge Assistant** addresses these issues through:
- **Hybrid Retrieval**: Combines pgvector dense semantic search with PostgreSQL `tsvector` full-text search via **Reciprocal Rank Fusion (RRF)**.
- **Cross-Encoder Reranking**: Re-evaluates top candidate chunks with cross-attention to maximize top-K precision.
- **Strict Grounding Contract**: The generation layer operates on an **evidence-first refusal principle**—if retrieved evidence is insufficient, it refuses to fabricate an answer.
- **Unified Relational & Vector Storage**: Single PostgreSQL 16 database with `pgvector` for transactional data, document metadata, audit logs, full-text indices, and vector embeddings.
- **Provider-Agnostic LLM Layer**: Pluggable support for Ollama (local/zero-cost), Azure OpenAI, and OpenAI-compatible endpoints.

---

## 2. High-Level Architecture

```mermaid
flowchart TD
    User([User / Browser])
    
    subgraph Frontend ["Presentation Layer"]
        UI["Web Application (React / Next.js)<br/>• Chat & Grounded Citations<br/>• Document Explorer<br/>• Search Pipeline Inspector<br/>• Evaluation Metrics"]
    end
    
    subgraph API ["Application Layer (FastAPI)"]
        Gateway["API Gateway & Middleware<br/>• Request Tracing (UUID)<br/>• CORS & Error Handlers"]
        DocIngest["Document Ingestion Pipeline<br/>• PDF / DOCX / TXT Extraction<br/>• Intelligent Semantic Chunking"]
        EmbedService["Embedding Service<br/>• Sentence-Transformers (384-dim)"]
        Retriever["Hybrid Retrieval (RRF)<br/>• pgvector Cosine Search<br/>• PostgreSQL Full-Text (tsvector)"]
        Reranker["Cross-Encoder Reranker<br/>• ms-marco-MiniLM-L-6-v2"]
        LLMOrchestrator["LLM Orchestrator<br/>• Provider Abstraction (Ollama / Azure / OpenAI)<br/>• Evidence Verification"]
        EvalEngine["Evaluation Engine<br/>• Recall@K & MRR<br/>• Faithfulness & Latency"]
    end

    subgraph Storage ["Persistence Layer (PostgreSQL + pgvector)"]
        DB[(PostgreSQL 16)]
        DocTable[("documents & ingestion_jobs")]
        ChunkTable[("document_chunks (vectors + tsvectors)")]
        EvalTable[("evaluation_runs & results")]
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
    
    Retriever <--> ChunkTable
    Retriever --> Reranker
    Reranker --> LLMOrchestrator
    LLMOrchestrator --> DB
    EvalEngine --> Retriever
    EvalEngine --> LLMOrchestrator
    EvalEngine --> EvalTable
```

Detailed architectural specifications and diagrams are available in [`docs/architecture.md`](docs/architecture.md).  
Architecture decision records (ADRs) are documented in [`docs/engineering-decisions.md`](docs/engineering-decisions.md).

---

## 3. Technology Stack

- **Backend Framework**: FastAPI, Pydantic v2, Uvicorn
- **Database & Vectors**: PostgreSQL 16, `pgvector`, SQLAlchemy 2.0 (Async), Alembic
- **Document Ingestion**: PyMuPDF (`fitz`), `python-docx`, text normalization
- **Embeddings**: `sentence-transformers` (`all-MiniLM-L6-v2`)
- **Reranking**: `cross-encoder/ms-marco-MiniLM-L-6-v2`
- **LLM Abstraction**: Custom protocol supporting Ollama, OpenAI, and Azure OpenAI
- **Testing**: `pytest`, `pytest-asyncio`, `httpx`
- **Containerization**: Docker, Docker Compose, Multi-stage builds

---

## 4. Quickstart Guide

### Prerequisites
- Python 3.11+
- Docker & Docker Compose (optional for local containerized deployment)

### Local Development Setup

1. **Clone and Navigate**:
   ```bash
   git clone <repository-url>
   cd enterprise-rag-knowledge-assistant
   ```

2. **Set up Virtual Environment**:
   ```bash
   python -m venv .venv
   # On Windows:
   .venv\Scripts\activate
   # On Linux/macOS:
   source .venv/bin/activate
   ```

3. **Install Dependencies**:
   ```bash
   pip install -r requirements-dev.txt
   ```

4. **Configure Environment**:
   ```bash
   copy .env.example .env    # Windows
   # or: cp .env.example .env # Linux/macOS
   ```

5. **Run the Test Suite**:
   ```bash
   pytest
   ```

6. **Start the API Server**:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   - OpenAPI Documentation: `http://localhost:8000/docs`
   - Health Probe: `http://localhost:8000/health`
   - Liveness Probe: `http://localhost:8000/ping`

---

## 5. Docker Deployment

Launch both PostgreSQL 16 (with `pgvector` pre-installed) and the FastAPI backend service:

```bash
docker compose up --build -d
```

Verify running containers:
```bash
docker compose ps
curl http://localhost:8000/health
```

---

## 6. Project Roadmap

- [x] **Phase 0**: Architecture & Planning (`docs/architecture.md`, `docs/engineering-decisions.md`)
- [x] **Phase 1**: Backend Foundation, Database Configuration, Health Probes & Docker
- [ ] **Phase 2**: Document Ingestion Pipeline (PDF, DOCX, TXT)
- [ ] **Phase 3**: Embedding Generation & pgvector Storage
- [ ] **Phase 4**: Dense Vector Retrieval
- [ ] **Phase 5**: PostgreSQL Full-Text Keyword Retrieval
- [ ] **Phase 6**: Hybrid Retrieval (Reciprocal Rank Fusion)
- [ ] **Phase 7**: Cross-Encoder Reranking
- [ ] **Phase 8**: LLM Generation & Evidence Grounding
- [ ] **Phase 9**: Source Citations & Quote Verification
- [ ] **Phase 10**: Empirical Evaluation Pipeline (Recall@K, MRR, Faithfulness)
- [ ] **Phase 11**: Production REST API Complete
- [ ] **Phase 12**: Enterprise Frontend Application
- [ ] **Phase 13**: Quality Assurance & Automated Testing
- [ ] **Phase 14**: Observability & Structured Logging
- [ ] **Phase 15**: Production Deployment (Azure Ready)
- [ ] **Phase 16**: Security Hardening
- [ ] **Phase 17**: Documentation & Recruiter Portfolio Polish
- [ ] **Phase 18**: Final Production Audit

