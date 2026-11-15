# Case Study: Enterprise RAG Knowledge Assistant

**Production-Grade Hybrid Precision Retrieval & Deterministic Citation Verification Platform**

*Author / Systems Engineer*: Senior AI & Platform Engineering Portfolio  
*Technology Stack*: Python 3.11, FastAPI, PostgreSQL 16, pgvector, Sentence-Transformers, Next.js 14, TypeScript, Docker, Prometheus, OpenTelemetry  
*Status*: Production-Ready / Fully Verified

---

## Executive Summary

The **Enterprise RAG Knowledge Assistant** is an end-to-end, enterprise-hardened Retrieval-Augmented Generation (RAG) platform designed to eliminate the three most prevalent failure modes of generative enterprise search:
1. **Search Blindness**: Naive semantic vector search misses critical exact keywords (error codes, SKU IDs, acronyms, policy identifiers).
2. **Hallucinated Citations**: Generative models fabricate source attributions or cite documents that do not substantiate their claims.
3. **Unmeasured Pipeline Quality**: Engineering teams iterate on prompts and chunking without empirical retrieval evaluation metrics.

To solve these problems, this platform pairs **PostgreSQL 16 native full-text search (`tsvector` + GIN)** with **`pgvector` dense vector search (HNSW)**, unifies them through **Reciprocal Rank Fusion ($k=60$)**, and refines candidate ordering via a **Cross-Encoder reranker** (`ms-marco-MiniLM-L-6-v2`). 

Generated answers pass through a **deterministic claim-level citation verification engine** that enforces strict source attribution before serving responses. The entire system is validated by **442 automated backend tests (including 100 security tests)**, **23 frontend tests**, and an offline **24-case empirical evaluation benchmark**.

---

## Architecture Overview

```
                                    ┌────────────────────────────────────────────────────────┐
                                    │               Next.js 14 Web Interface                 │
                                    │    (Assistant / Search Lab / Evidence / Observability) │
                                    └──────────────────────────┬─────────────────────────────┘
                                                               │ HTTP / JSON
                                                               ▼
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│                                FastAPI Gateway & Middlewares                               │
│            [Trace Propagation]  [Rate Limiter]  [JWT / RBAC Auth]  [PII Redactor]           │
└──────────────────────────────────────────────┬─────────────────────────────────────────────┘
                                               │
                                               ▼
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│                              Parallel Precision Retrieval                                  │
│                                                                                            │
│       ┌─────────────────────────────────────┐       ┌──────────────────────────────┐       │
│       │        Dense Semantic Search        │       │     Sparse Lexical Search    │       │
│       │  all-MiniLM-L6-v2 (384-d Cosine)    │       │   PostgreSQL tsvector + GIN  │       │
│       │      pgvector HNSW (m=16)           │       │   ts_rank_cd / websearch     │       │
│       └──────────────────┬──────────────────┘       └──────────────┬───────────────┘       │
│                          │                                         │                       │
│                          └────────────────────┬────────────────────┘                       │
│                                               │                                            │
│                                               ▼                                            │
│                              Reciprocal Rank Fusion (k=60)                                 │
│                               (Top 15 Candidate Pool)                                      │
│                                               │                                            │
│                                               ▼                                            │
│                              Cross-Encoder Reranking                                       │
│                       ms-marco-MiniLM-L-6-v2 (Top 5 Chunks)                                │
└──────────────────────────────────────────────┬─────────────────────────────────────────────┘
                                               │
                                               ▼
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│                             Grounded Generation & Verification                             │
│                                                                                            │
│  1. Zero-Evidence Check ──► 2. Prompt Assembly ──► 3. LLM Synthesis ──► 4. Verification   │
│     (Short-circuit if           (<untrusted_evidence>     (Ollama / Local    (Bounds Check │
│      relevance < threshold)      Token Budget: 2000)       or Remote API)     Claim Match) │
└──────────────────────────────────────────────┬─────────────────────────────────────────────┘
                                               │
                                               ▼
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 Observability & Telemetry                                  │
│            [Prometheus /metrics]  [OpenTelemetry Tracing]  [Structured Audit Logs]          │
└────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Technical Deep Dives

### 1. Hybrid Precision Retrieval Engine
* **The Problem**: Pure vector search is susceptible to semantic dilution, frequently failing when users search for exact technical terms or alphanumeric IDs (e.g., `"ERR_AUTH_042"` or `"Clause 14.3.2"`). Pure keyword search fails on conceptual questions without exact term overlaps.
* **The Solution**: 
  - **Dense Channel**: Encodes queries into 384-dimensional dense vectors using `all-MiniLM-L6-v2` and searches an HNSW index (`m=16`, `ef_construction=64`, metric: `cosine`).
  - **Sparse Lexical Channel**: Uses native PostgreSQL full-text search (`tsvector` column, GIN index, `websearch_to_tsquery('english', ...)`), scored via `ts_rank_cd` (Cover Density).
  - **Reciprocal Rank Fusion (RRF)**: Combines dense and sparse results without requiring fragile score calibration:
    $$RRF(d) = \sum_{m \in \{\text{dense}, \text{sparse}\}} \frac{1}{60 + r_m(d)}$$

### 2. Cross-Encoder Reranking
* **The Problem**: Bi-encoders compress entire chunks into single static vectors, losing token-to-token cross-attention interactions. In a pool of 15 candidate chunks, the most contextually relevant snippet is rarely at rank #1.
* **The Solution**: 
  - Candidate chunks are evaluated using `cross-encoder/ms-marco-MiniLM-L-6-v2`.
  - The model performs full cross-attention across the concatenated `(query, chunk)` sequence simultaneously.
  - The top 5 highest-scoring chunks are selected for the generative context, prioritizing optimal evidence placement in position `[S1]`.

### 3. Deterministic Claim-Level Evidence Verification
* **The Problem**: LLMs frequently hallucinate sources, cite non-existent chunks (e.g., citing `[S4]` when only 2 chunks were provided), or generate claims that contradict the referenced text.
* **The Solution**: The `/api/v1/ask/verified` endpoint executes a three-stage verification pipeline in <2 ms on CPU:
  1. **Citation Bounds Checking**: Scans all `[Sn]` citations and confirms $1 \le n \le N_{\text{retrieved}}$. Phantom citations immediately fail verification.
  2. **Claim-Level Grounding**: Decomposes answers into individual sentences and measures token-level overlap against the specific cited source chunk.
  3. **Contradiction Detection**: Applies negation heuristics to flag conflicting assertions between the claim and the source text.

---

## Empirical Benchmark & Ablation Study

Retrieval performance was evaluated using an offline 24-case golden evaluation dataset (`rag_eval_v1.jsonl`) representing diverse enterprise information-seeking patterns.

### Empirical Ablation Matrix

| Retrieval Mode | Hit Rate | Recall@5 | MRR | NDCG@5 | Latency (Mean) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Sparse Lexical Search** (PostgreSQL GIN) | 0.7917 | 0.3646 | 0.7917 | 0.4601 | **4.09 ms** |
| **Dense Semantic Vector** (pgvector HNSW) | 0.8750 | 0.3993 | 0.8542 | 0.4980 | 26.28 ms |
| **Hybrid Search** (RRF $k=60$) | 0.8750 | 0.3993 | 0.8333 | 0.4885 | 25.46 ms |
| **Hybrid + Cross-Encoder Reranked** | **0.8750** | **0.3993** | **0.8750** | **0.5052** | 175.93 ms |

*Measurements taken under containerized execution on host CPU. Sample size: 24 test cases across 4 retrieval runs.*

### Critical Engineering Findings
1. **Reranking Justification**: Cross-Encoder reranking delivered the highest **MRR (0.8750)** and **NDCG@5 (0.5052)**, ensuring the single best evidence chunk appears in position `[S1]`. This directly enhances prompt grounding quality, justifying the ~150 ms CPU compute investment.
2. **Empirical Discipline**: Pure Hybrid (RRF) without reranking yielded slightly lower MRR (0.8333) than pure vector search (0.8542) on this dataset, as lexical false-positives occasionally displaced a top vector match. This highlights why empirical evaluation must precede production deployment.

---

## Production Security & Hardening

Security was engineered into the core architecture rather than bolted on as an afterthought:

* **100 Dedicated Security Tests**: Automated suite in `tests/security/` covering JWT signature manipulation, SQL injection vectors, path traversal, rate limiting enforcement, and prompt injection attacks.
* **Prompt Injection Defense**: All retrieved context chunks are encapsulated inside an `<untrusted_retrieved_evidence>` XML tag boundary. The system prompt explicitly directs the model to treat enclosed text as inert reference data.
* **PII Redaction**: Pre-log sanitization filters automatically mask SSNs, email addresses, phone numbers, and API tokens before events reach OpenTelemetry spans or stdout logs.
* **Container Hardening**: Multi-stage Docker builds run under an unprivileged user (`appuser`, UID 10001), drop all Linux capabilities (`cap_drop: ALL`), and mount a read-only root filesystem.

---

## Technical Debt & Honest Limitations

* **CPU Latency Ceiling**: Cross-encoder inference on CPU takes ~150 ms. Scaling beyond 10 concurrent QPS requires GPU worker offloading or INT8 ONNX quantization.
* **Parser Boundaries**: Document ingestion supports clean digital PDFs, Markdown, and DOCX, but lacks an OCR pipeline (Tesseract/Vision) for scanned documents or complex multi-column layouts.
* **State Localization**: The rate limiter and trace buffer operate in-memory within the local Python process. Multi-replica cloud deployment requires backing these with a shared Redis cluster.

---

## Key Takeaways

1. **Database Consolidation**: Running vector search and full-text search inside PostgreSQL 16 eliminates the operational overhead and synchronization bugs of external vector databases.
2. **Deterministic Verification Over LLM Judges**: Deterministic citation verification provides mathematically reproducible validation in <2 ms without incurring recursive LLM inference costs.
3. **Rigorous Quality Culture**: With 442 backend tests, 23 frontend tests, and offline regression evaluation, every architectural enhancement is provably validated.
