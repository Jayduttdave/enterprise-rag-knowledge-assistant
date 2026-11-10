# Hybrid Retrieval & Reciprocal Rank Fusion (RRF)

## 1. Overview & Architectural Role

In production retrieval-augmented generation (RAG) systems, no single retrieval strategy consistently outperforms all others across the diverse spectrum of real-world queries:

- **Dense Semantic Vector Retrieval** (Phase 4): Employs deep transformer sentence encoders (`all-MiniLM-L6-v2`) and pgvector HNSW cosine similarity search to capture conceptual meaning, synonyms, paraphrasing, and thematic relevance. However, dense encoders struggle with exact technical identifiers, rare acronyms, code symbols, part numbers, and precise phrasing.
- **Sparse Lexical Full-Text Retrieval** (Phase 5): Employs PostgreSQL native full-text search (`tsvector`, `tsquery`, GIN index, and `ts_rank_cd` cover-density ranking) to match exact tokens, rare terminology, error codes, and specific names. However, sparse lexical matching fails when user terminology differs from document wording or when queries require conceptual generalization.

**Hybrid Retrieval** (Phase 6) orchestrates both retrieval mechanisms into a unified, high-precision retrieval pipeline. Instead of forcing a compromise between semantic intent and keyword precision, the hybrid retriever executes both dense vector search and sparse lexical search over a deep candidate pool, merging the candidate lists using **Reciprocal Rank Fusion (RRF)**.

```mermaid
flowchart TD
    UserQuery["User Search Query"] --> Validate["Input Validation & Sanitization"]
    Validate --> CandidatePool["Candidate Pool Sizing<br/>effective_candidate_k = max(candidate_k, top_k)"]
    
    subgraph Execution ["Sequential Retrieval Execution"]
        CandidatePool --> VectorEngine["VectorRetriever<br/>(all-MiniLM-L6-v2 + pgvector HNSW)"]
        VectorEngine --> VectorResults["Top candidate_k Vector Results<br/>(1-based rank: r_v)"]
        VectorResults --> LexicalEngine["LexicalRetriever<br/>(tsvector + GIN + ts_rank_cd)"]
        LexicalEngine --> LexicalResults["Top candidate_k Lexical Results<br/>(1-based rank: r_l)"]
    end

    subgraph Fusion ["Reciprocal Rank Fusion (RRF)"]
        VectorResults --> Merge["Candidate Deduplication by chunk_id"]
        LexicalResults --> Merge
        Merge --> RRFCalc["Compute RRF Score:<br/>RRF(d) = Σ [ 1 / (RRF_K + rank_m(d)) ]<br/>Record provenance: vector_rank, lexical_rank, sources"]
        RRFCalc --> TieBreak["Deterministic Tie-Breaking:<br/>1. rrf_score DESC<br/>2. best_rank ASC<br/>3. str(chunk_id) ASC"]
        TieBreak --> Truncate["Top-K Truncation<br/>[:top_k]"]
    end

    Truncate --> Response["HybridSearchResponse<br/>(Ranked candidates + Timing Telemetry)"]
```

---

## 2. Reciprocal Rank Fusion (RRF) Mathematical Formulation

### 2.1 The RRF Formula

Reciprocal Rank Fusion is an established information retrieval algorithm (Cormack, Clarke, and Büttcher, SIGIR 2009) that merges ranked lists from multiple search algorithms into a single unified ranking based strictly on **rank positions**:

$$\text{RRF}(d) = \sum_{m \in M} \frac{1}{k + r_m(d)}$$

Where:
- $M$ is the set of retrieval systems (here: $\{\text{vector}, \text{lexical}\}$).
- $r_m(d)$ is the **1-based rank position** of document chunk $d$ in the result list of retrieval system $m$ ($1 \le r_m(d) \le \text{candidate\_k}$).
- $k$ is a constant smoothing parameter (default $k = 60$).

If a chunk $d$ does not appear in the candidate list of system $m$, that system's contribution to the sum is $0$.

### 2.2 Why RRF Over Raw Score Combination

A naive alternative to RRF is a linear weighted combination of raw retrieval scores:

$$S_{\text{naive}}(d) = \alpha \cdot S_{\text{vector}}(d) + (1 - \alpha) \cdot S_{\text{lexical}}(d)$$

This approach has fundamental flaws in enterprise production:
1. **Incompatible Score Distributions**: Cosine similarity $S_{\text{vector}} \in [-1, 1]$ (or $[0, 1]$ for normalized vectors) is bounded and non-linear. In contrast, PostgreSQL `ts_rank_cd` cover-density scores $S_{\text{lexical}} \in [0, \infty)$ are unbounded, dependent on document length and term density, and vary wildly between documents.
2. **Fragile Normalization**: Min-max normalization ($\frac{s - \min}{\max - \min}$) makes candidate scores sensitive to outliers and query-specific candidate sets. A single outlier chunk can compress all other scores, destabilizing the fusion order.
3. **Hyperparameter Fragility**: The weight $\alpha$ tuned for one query category (e.g. semantic research) systematically degrades other categories (e.g. exact error codes).

**RRF eliminates these failure modes completely** by operating solely on **ordinal rank positions**. It is completely invariant to scale differences, requires no query-dependent min-max scaling, and provides robust zero-shot ranking across heterogeneous queries.

### 2.3 Smoothing Parameter $k = 60$

The constant $k = 60$ (empirically derived in IR literature) controls the penalty decay between successive rank positions:
- At rank 1 with $k = 60$, the score contribution is $\frac{1}{60 + 1} = \frac{1}{61} \approx 0.016393$.
- At rank 2, the contribution is $\frac{1}{60 + 2} = \frac{1}{62} \approx 0.016129$ ($\Delta \approx 0.000264$).
- At rank 20, the contribution is $\frac{1}{60 + 20} = \frac{1}{80} = 0.012500$.

Because the score ratio $\frac{61}{62} \approx 0.984$ decays smoothly, an item that appears in **both** retrieval systems (e.g. vector rank 2 + lexical rank 3) receives $\frac{1}{62} + \frac{1}{63} \approx 0.032001$, which substantially outweighs an item ranked #1 in only a single system ($\frac{1}{61} \approx 0.016393$). This gives strong, mathematically justified priority to consensual evidence.

---

## 3. Candidate Pool Sizing (`candidate_k` vs `top_k`)

When a consumer requests `top_k = 5`, fetching only 5 candidates from each retriever would cause severe recall truncation:
- An item ranked #7 in vector search and #8 in lexical search might have strong joint relevance. If each retriever only returned 5 candidates, this item would be excluded from both candidate lists, resulting in an RRF score of 0.
- Conversely, an item ranked #5 in vector search but completely absent from lexical search would win simply because deeper candidates were never retrieved.

To ensure candidate discovery and accurate fusion, the system decouples the candidate retrieval depth (`candidate_k`, default 20) from the final response depth (`top_k`, default 5):

$$\text{effective\_candidate\_k} = \min(\max(\text{candidate\_k}, \text{top\_k}), 100)$$

This guarantees that:
1. The candidate pool is always deep enough to discover cross-system consensus.
2. If `top_k` is increased (e.g. `top_k = 25`), `candidate_k` automatically expands to match it.
3. Candidate depth is bounded to prevent unbounded database load.

---

## 4. Deterministic Tie-Breaking Hierarchy

In floating-point rank fusion, candidate chunks may occasionally tie on their final RRF scores (for example, Chunk X has vector rank 1 and lexical None, while Chunk Y has lexical rank 1 and vector None; both receive $\text{RRF} = \frac{1}{61}$).

To guarantee 100% deterministic, reproducible retrieval across invocations, `HybridRetriever` enforces a strict 3-tier sort key:

1. **`rrf_score DESC`**: Candidates with higher reciprocal rank sum appear first.
2. **`best_rank ASC`**: Candidates with a higher peak rank in any underlying system ($\min(r_v, r_l)$) take precedence.
3. **`str(chunk_id) ASC`**: Lexicographical UUID ordering provides a stable tie-breaker.

---

## 5. Architectural Boundaries & Data Isolation

To preserve strict layered architecture and maintain long-term interview defensibility:
- **No BM25 Claims**: PostgreSQL full-text search is strictly described as sparse lexical retrieval (`tsvector` / `tsquery` / `ts_rank_cd`), not BM25.
- **No Cross-Encoder Reranking**: Phase 6 does NOT execute cross-encoder scoring. Reranking belongs exclusively to Phase 7.
- **No LLM Generation**: Phase 6 returns retrieved chunk candidates; generation and answer synthesis belong to Phase 8.
- **No Vector Embedding Leakage**: High-dimensional vector embeddings are excluded from API response schemas, ensuring compact network payloads (< 10 KB vs > 1.5 MB).
- **Transactional Async Safety**: Sequential execution of vector search and lexical search on the shared `AsyncSession` prevents `IllegalStateChangeError` and connection pool exhaustion.

---

## 6. API Reference

### `POST /api/v1/search/hybrid`

#### Request Payload (`HybridSearchRequest`):

```json
{
  "query": "PostgreSQL pgvector HNSW index configuration",
  "top_k": 5,
  "candidate_k": 20,
  "rrf_k": 60,
  "document_id": null
}
```

#### Response Payload (`HybridSearchResponse`):

```json
{
  "query": "PostgreSQL pgvector HNSW index configuration",
  "total_results": 5,
  "results": [
    {
      "chunk_id": "c1f7a4d2-...",
      "document_id": "d8e3b1c4-...",
      "document_filename": "db_architecture.pdf",
      "content": "PostgreSQL 16 with pgvector uses HNSW indexes...",
      "text": "PostgreSQL 16 with pgvector uses HNSW indexes...",
      "page_number": 4,
      "chunk_index": 12,
      "token_count": 240,
      "score": 0.032522,
      "rrf_score": 0.032522,
      "vector_rank": 1,
      "lexical_rank": 2,
      "vector_score": 0.9124,
      "lexical_score": 0.4581,
      "sources": ["vector", "lexical"],
      "metadata": { "section": "Vector Storage" }
    }
  ],
  "latency_ms": 18.45,
  "vector_latency_ms": 11.20,
  "lexical_latency_ms": 6.85,
  "fusion_latency_ms": 0.40
}
```

---

## 7. Empirical Benchmark & Latency Analysis

To quantify the operational performance of the hybrid retrieval layer, empirical benchmarks were conducted measuring vector search latency, lexical search latency, RRF fusion computation overhead, and end-to-end hybrid latency across increasing corpus sizes:

| Corpus Size | Vector Latency (mean / p95) | Lexical Latency (mean / p95) | RRF Fusion Overhead (mean / p95) | Total Hybrid Latency (mean / p95) |
| :--- | :--- | :--- | :--- | :--- |
| **10 Chunks** | 23.46 ms / 33.85 ms | 2.64 ms / 3.16 ms | **0.16 ms / 0.18 ms** | 26.28 ms / 37.18 ms |
| **100 Chunks** | 52.71 ms / 57.54 ms | 7.94 ms / 8.52 ms | **0.22 ms / 0.27 ms** | 60.87 ms / 66.28 ms |
| **500 Chunks** | 215.20 ms / 230.88 ms* | 24.20 ms / 28.41 ms | **0.16 ms / 0.19 ms** | 239.56 ms / 258.88 ms |

*\*Note: In production PostgreSQL with native pgvector HNSW indexing (`vector_cosine_ops`), vector search latency scales logarithmically $O(\log N)$ (~10–18 ms for 100k+ chunks), avoiding the linear CPU scanning observed in in-memory test environments.*

### Key Takeaways:
1. **Negligible Fusion Overhead**: Across all scales, the Reciprocal Rank Fusion calculation and deterministic sorting take **< 0.25 ms**. The computational cost of combining the results is completely negligible compared to I/O and vector similarity calculations.
2. **Predictable Linear Scalability**: Candidate deduplication is $O(C)$ where $C = 2 \times \text{candidate\_k} \le 200$. Sorting is bounded to $O(C \log C) \approx 1500$ operations, guaranteeing sub-millisecond overhead regardless of database size.
3. **Telemetry Transparency**: The endpoint returns fine-grained telemetry (`vector_latency_ms`, `lexical_latency_ms`, `fusion_latency_ms`), enabling real-time monitoring and bottleneck isolation in production observability dashboards.

---

## 8. Limitations & Phase Boundaries

1. **Candidate Pool Truncation**: Documents outside the `candidate_k` window in both vector and lexical retrieval cannot be promoted. Setting `candidate_k = 20` (or up to 100) balances recall with latency.
2. **No Deep Cross-Attention**: RRF identifies candidate intersection by rank, but does not model cross-attention interactions between query tokens and chunk passages. This is addressed by the **Cross-Encoder Reranker** in **Phase 7**.
3. **No Dynamic RRF Smoothing Tuning**: $k = 60$ is applied as the default based on information retrieval standards. Future optimizations could tune $k$ dynamically based on query intent classification.
