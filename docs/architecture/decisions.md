# Architecture Decision Records (ADRs)
## Enterprise RAG Knowledge Assistant

---

## Index of Architectural Decisions

- [ADR-001: PostgreSQL 16 + pgvector as Unified Storage Layer](#adr-001-postgresql-16--pgvector-as-unified-storage-layer)
- [ADR-002: HNSW Indexing for Dense Vector Retrieval](#adr-002-hnsw-indexing-for-dense-vector-retrieval)
- [ADR-003: Native PostgreSQL Full-Text Search over External Elasticsearch / BM25](#adr-003-native-postgresql-full-text-search-over-external-elasticsearch--bm25)
- [ADR-004: Reciprocal Rank Fusion (RRF) over Linear Score Interpolation](#adr-004-reciprocal-rank-fusion-rrf-over-linear-score-interpolation)
- [ADR-005: Cross-Encoder Precision Reranking in Two-Stage Pipeline](#adr-005-cross-encoder-precision-reranking-in-two-stage-pipeline)
- [ADR-006: SentenceTransformer all-MiniLM-L6-v2 (384-d) for Embeddings](#adr-006-sentencetransformer-all-minilm-l6-v2-384-d-for-embeddings)
- [ADR-007: Provider Abstraction for LLM Backends (Ollama / OpenAI / Mock)](#adr-007-provider-abstraction-for-llm-backends-ollama--openai--mock)
- [ADR-008: Grounded Generation Contract & Zero-Evidence Short-Circuit](#adr-008-grounded-generation-contract--zero-evidence-short-circuit)
- [ADR-009: Independent Programmatic Verification over LLM Self-Evaluation](#adr-009-independent-programmatic-verification-over-llm-self-evaluation)
- [ADR-010: Version-Controlled Deterministic Evaluation Suite](#adr-010-version-controlled-deterministic-evaluation-suite)
- [ADR-011: Prometheus Metrics Exposition & In-Memory Trace Buffer](#adr-011-prometheus-metrics-exposition--in-memory-trace-buffer)
- [ADR-012: Process-Local In-Memory Sliding-Window Rate Limiter](#adr-012-process-local-in-memory-sliding-window-rate-limiter)
- [ADR-013: CPU-Only Inference Design for Cloud Portability](#adr-013-cpu-only-inference-design-for-cloud-portability)

---

### ADR-001: PostgreSQL 16 + pgvector as Unified Storage Layer
- **Context**: Enterprise RAG requires relational metadata (documents, users, sessions), high-dimensional vector embeddings, and inverted text search indices.
- **Decision**: Adopt PostgreSQL 16 with the official `pgvector` extension as the single unified persistence engine.
- **Reason**: Consolidates relational data, vector search, and full-text search into one ACID-compliant engine. Eliminates data synchronization drift across multiple databases.
- **Trade-offs**: Slightly lower raw query throughput compared to specialized distributed vector databases (Pinecone, Milvus, Qdrant) at scale beyond 10M vectors.
- **Alternatives Considered**: Pinecone (vendor lock-in, recurring SaaS cost, multi-system sync latency); Milvus (high operational complexity for sub-million vector corpora).

---

### ADR-002: HNSW Indexing for Dense Vector Retrieval
- **Context**: Approximate Nearest Neighbor (ANN) search over 384-dimensional dense vectors requires sub-20ms latency.
- **Decision**: Use Hierarchical Navigable Small World (`HNSW`) index (`m=16, ef_construction=64`) with cosine distance operator (`<=>`).
- **Reason**: HNSW provides superior recall-speed Pareto frontier compared to IVFFlat without requiring pre-training or periodic index retraining when new documents are ingested.
- **Trade-offs**: Higher index build time and higher memory footprint than IVFFlat.
- **Alternatives Considered**: `IVFFlat` (lower recall, requires post-load clustering and index rebuilding after significant inserts).

---

### ADR-003: Native PostgreSQL Full-Text Search over External Elasticsearch / BM25
- **Context**: Lexical retrieval is necessary to catch exact technical tokens and serial numbers missed by semantic vector search.
- **Decision**: Implement native PostgreSQL full-text search using `tsvector`, GIN index, `websearch_to_tsquery`, and `ts_rank_cd`. Do not introduce Elasticsearch or standalone BM25 engines.
- **Reason**: Operates in the same transactional boundary as vectors, eliminating external ETL pipelines and synchronization delays. GIN index lookup takes 1-4ms.
- **Trade-offs**: `ts_rank_cd` is cover-density based rather than true BM25 probabilistic term saturation, meaning term frequency saturation is less pronounced.
- **Alternatives Considered**: Elasticsearch (operational overhead of a separate JVM cluster, cluster sync latency); SQLite FTS5 (insufficient multi-user concurrency for production).

---

### ADR-004: Reciprocal Rank Fusion (RRF) over Linear Score Interpolation
- **Context**: Vector cosine similarity produces scores in $[-1.0, 1.0]$, while PostgreSQL `ts_rank_cd` produces unbounded scores in $[0.0, \infty)$.
- **Decision**: Combine vector and lexical rankings using Reciprocal Rank Fusion: $RRF(d) = \sum_{m} \frac{1}{60 + r_m(d)}$.
- **Reason**: RRF is scale-invariant and score-agnostic. It eliminates the need for arbitrary min-max calibration or fragile weighting heuristics ($0.7 \times \text{vector} + 0.3 \times \text{lexical}$) that break under distribution shifts.
- **Trade-offs**: Discards fine-grained semantic distance margins in favor of pure relative rank positions.
- **Alternatives Considered**: Weighted linear score interpolation (fragile calibration, fails when lexical query score spikes).

---

### ADR-005: Cross-Encoder Precision Reranking in Two-Stage Pipeline
- **Context**: Bi-encoders compute query and chunk embeddings independently, losing token-to-token cross-attention nuance.
- **Decision**: Implement a two-stage retrieval pipeline: retrieve `candidate_k = 20` chunks via Hybrid RRF, then rerank with `cross-encoder/ms-marco-MiniLM-L-6-v2` to select `top_k = 5`.
- **Reason**: Improves Mean Reciprocal Rank ($0.8750$) and NDCG@5 ($0.5052$), placing the most relevant evidence in position $S1$.
- **Trade-offs**: Adds $\sim 150\text{ ms}$ latency for 20 candidate pairs on CPU.
- **Alternatives Considered**: Bi-encoder only (faster, but lower NDCG and lower MRR); Full-corpus cross-encoding (computationally impossible at query time).

---

### ADR-006: SentenceTransformer all-MiniLM-L6-v2 (384-d) for Embeddings
- **Context**: Dense vector retrieval requires a lightweight, performant embedding model capable of running on CPU.
- **Decision**: Standardize on `sentence-transformers/all-MiniLM-L6-v2` with 384 dimensions.
- **Reason**: Excellent balance of retrieval quality, inference speed ($<25\text{ ms}$ warm), and memory footprint ($~80\text{ MB}$ weights).
- **Trade-offs**: Lower semantic depth than 768-d or 1536-d models (e.g. OpenAI `text-embedding-3-small`).
- **Alternatives Considered**: `text-embedding-3-small` (external API latency, cost per token, third-party dependency); BGE-large (too heavy for budget CPU inference).

---

### ADR-007: Provider Abstraction for LLM Backends (Ollama / OpenAI / Mock)
- **Context**: The application must run locally on developer workstations (via Ollama or Mock) and deploy to cloud environments (via OpenAI/Azure).
- **Decision**: Abstract LLM backends behind `BaseLLMProvider` interface with dynamic factory instantiation (`get_llm_provider`).
- **Reason**: Decouples application logic from specific model vendors. Allows instant swapping via `LLM_PROVIDER` environment variable without code changes.
- **Trade-offs**: Requires common denominator parameter schema across heterogeneous providers.
- **Alternatives Considered**: Direct hardcoded OpenAI SDK client (precludes offline testing and local private deployment).

---

### ADR-008: Grounded Generation Contract & Zero-Evidence Short-Circuit
- **Context**: Hallucinations occur most frequently when models are forced to answer questions about unindexed topics.
- **Decision**: Enforce strict grounding prompts with canonical refusal responses, and immediately short-circuit refusal when retrieval returns 0 candidates.
- **Reason**: Eliminates hallucinations on unsupported queries and saves 100% of LLM token costs for out-of-domain questions.
- **Trade-offs**: Requires conservative refusal classification to avoid false refusals on valid queries.
- **Alternatives Considered**: Allowing the LLM to speculate with low-confidence disclaimers (rejected due to enterprise compliance standards).

---

### ADR-009: Independent Programmatic Verification over LLM Self-Evaluation
- **Context**: Asking an LLM to evaluate its own output is susceptible to confirmation bias and sycophancy.
- **Decision**: Build an independent verification engine (`SourceValidator`, `ClaimExtractor`, `EvidenceVerifier`) that evaluates citations and entailment against authentic database chunk UUIDs.
- **Reason**: Programmatic verification is deterministic, auditable, reproducible, and immune to generative self-justification.
- **Trade-offs**: Requires explicit claim extraction logic and localized character offset resolution.
- **Alternatives Considered**: LLM-as-a-judge prompt asking *"Did you answer accurately?"* (non-deterministic and untrustworthy).

---

### ADR-010: Version-Controlled Deterministic Evaluation Suite
- **Context**: Evaluating RAG systems using live web searches or ad-hoc queries makes regression detection impossible.
- **Decision**: Implement an automated evaluation runner executing against versioned JSONL datasets (`rag_eval_v1.jsonl`, 24 cases) with automated regression assertions.
- **Reason**: Enables repeatable CI/CD benchmarking and quantitative measurement of recall, MRR, grounding, and latency.
- **Trade-offs**: Dataset curation requires upfront engineering effort to create representative cases across all 9 query topologies.
- **Alternatives Considered**: Ad-hoc manual prompt testing (unreproducible and unscientific).

---

### ADR-011: Prometheus Metrics Exposition & In-Memory Trace Buffer
- **Context**: Real-time production visibility into latencies, active connections, token usage, and error codes is mandatory.
- **Decision**: Expose native Prometheus metrics at `/metrics` and maintain a bounded in-memory FIFO trace buffer (500 traces) accessible via REST.
- **Reason**: Standardized monitoring compatible with any Prometheus/Grafana stack without requiring heavy APM agents for baseline visibility.
- **Trade-offs**: In-memory trace buffer is lost on process restart and not shared across replicas.
- **Alternatives Considered**: External OpenTelemetry collector (high infrastructure overhead for initial deployment).

---

### ADR-012: Process-Local In-Memory Sliding-Window Rate Limiter
- **Context**: The API must prevent request flooding and DoS attacks against expensive reranking and generation endpoints.
- **Decision**: Implement an asynchronous in-memory sliding-window rate limiter with tiered limits (standard, expensive, probe).
- **Reason**: Zero external infrastructure dependencies (e.g. Redis) for single-container or edge deployments.
- **Trade-offs**: Rate limits are process-local and do not coordinate across multiple container replicas. (Documented in Secure Deployment Runbook for Redis migration).
- **Alternatives Considered**: Global Redis rate limiting (introduced operational complexity for standalone deployment).

---

### ADR-013: CPU-Only Inference Design for Cloud Portability
- **Context**: GPU instances (e.g. AWS g4dn, NVIDIA A10G) are expensive and frequently subject to cloud quota constraints.
- **Decision**: Select transformer models (`all-MiniLM-L6-v2` and `ms-marco-MiniLM-L-6-v2`) that execute comfortably within standard multi-core CPU budgets.
- **Reason**: The entire backend can run on a $7-$15/month commodity cloud VM or container (1-2 vCPU, 2GB RAM) without requiring GPUs.
- **Trade-offs**: Reranker latency is $\sim 150\text{ ms}$ instead of $\sim 15\text{ ms}$ on GPU.
- **Alternatives Considered**: Mandatory GPU deployment (prohibitive infrastructure cost for portfolio deployment).
