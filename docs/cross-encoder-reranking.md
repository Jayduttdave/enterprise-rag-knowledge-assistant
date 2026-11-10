# Cross-Encoder Reranking

## 1. Overview & Architectural Role

First-stage retrieval systems (whether dense vector search, sparse lexical search, or their hybrid combination via Reciprocal Rank Fusion) operate primarily as **recall-oriented** candidate generators. They efficiently scan hundreds of thousands of document chunks to identify a small candidate pool (e.g., top 20 chunks).

However, first-stage retrieval relies on **bi-encoder** representations: the search query and document passages are mapped independently into low-dimensional vector spaces or token bags. While this enables $O(1)$ query embedding and $O(\log N)$ approximate nearest neighbor search via HNSW indexes, it inherently loses **token-to-token cross-attention** between the query and candidate passages.

**Phase 7** introduces **Cross-Encoder Precision Reranking** as a second-stage re-ordering layer between candidate fusion (Phase 6) and future LLM generation (Phase 8):

```mermaid
flowchart TD
    UserQuery["User Search Query"] --> HybridPool["Hybrid Candidate Retrieval (Phase 6)<br/>VectorRetriever + LexicalRetriever + RRF<br/>(Candidate Pool: candidate_k = 20)"]
    
    subgraph Precision ["Stage 2: Precision Reranking (Phase 7)"]
        HybridPool --> PairBuilder["Construct (Query, Chunk) Pairs<br/>[(q, c_1), (q, c_2), ..., (q, c_K)]"]
        PairBuilder --> CrossEncoder["Cross-Encoder Inference<br/>(cross-encoder/ms-marco-MiniLM-L-6-v2)<br/>Full Cross-Attention Self-Attention"]
        CrossEncoder --> RawScores["Raw Relevance Logits<br/>rerank_score in (-inf, +inf)"]
        RawScores --> DeterministicSort["Deterministic Tie-Breaking Sort:<br/>1. rerank_score DESC<br/>2. original rrf_score DESC<br/>3. str(chunk_id) ASC"]
        DeterministicSort --> TopKTruncation["Top-K Truncation<br/>[:top_k = 5]"]
    end

    TopKTruncation --> EnrichedResults["RerankedSearchResponse<br/>(Preserves vector_rank, lexical_rank, rrf_score, rerank_score)"]
    EnrichedResults --> ContextWindow["[Phase 8] Verified Context Window for LLM Generation"]
```

---

## 2. Bi-Encoder vs. Cross-Encoder Architecture

| Feature | Bi-Encoder (Dense Vector Search) | Cross-Encoder (Reranking) |
| :--- | :--- | :--- |
| **Input Structure** | Encodes $q$ and $d$ separately: $E(q)$ and $E(d)$ | Concatenates query and passage: $[CLS] \ q \ [SEP] \ d \ [SEP]$ |
| **Attention Mechanism** | Intra-query attention and intra-document attention only | Full bidirectional cross-attention across **all** query and document tokens simultaneously |
| **Computational Complexity** | $O(1)$ query encoding + $O(\log N)$ HNSW index search | $O(K \times L^2)$ transformer forward passes for $K$ candidates of length $L$ |
| **Scalability** | Scalable across millions of indexed passages | Feasible only over small candidate pools ($K \le 50$) |
| **Semantic Nuance** | Struggles with negation, word order, exact phrasing | Accurately models semantic qualification, negation, and token dependencies |
| **Primary Purpose** | **High Recall** (candidate filtering) | **High Precision** (candidate ranking) |

---

## 3. Model Selection & Specifications

The cross-encoder layer uses **`cross-encoder/ms-marco-MiniLM-L-6-v2`**:
- **Base Architecture**: 6-layer MiniLM transformer with 384 hidden dimensions and 12 attention heads (~22.7 million parameters).
- **Training Corpus**: Fine-tuned on the Microsoft MARCO (Machine Reading Comprehension) passage ranking dataset over 500,000+ real-world search queries and 8.8M passages using binary cross-entropy loss.
- **Input Limit (`RERANKER_MAX_LENGTH`)**: 512 tokens (subword tokenization handled automatically by the model tokenizer).
- **Runtime Footprint**: ~80 MB model weights on disk; ~250 MB RAM allocation at runtime.
- **Hardware Agnostic**: Executes on CPU by default with zero CUDA dependencies, while supporting GPU acceleration (`cuda`) via PyTorch.

---

## 4. Score Semantics

The model outputs raw **relevance logits**:
- **Score Scale**: Unbounded real numbers ($-\infty, \infty$). On the MS MARCO dataset, logits typically range from approximately $-11.0$ (strongly irrelevant) to $+11.0$ (highly relevant).
- **Interpretation**: **Higher score = greater relevance**.
- **No Artificial Normalization**: Scores are deliberately **NOT** squeezed via min-max normalization or sigmoid functions. Normalizing raw logits across small candidate pools compresses relative margins and distorts ranking stability.
- **Field Nomenclature**: The score is exposed explicitly as `rerank_score` (and aliased to `score`). It is never misidentified as cosine similarity, probability, or confidence percentage.

---

## 5. Candidate Pool Flow & Two-Stage Separation

The cross-encoder reranks **only** the candidate pool returned by the hybrid retrieval layer, never the full corpus:

$$\text{All Chunks } (N = 100{,}000) \xrightarrow[\text{HNSW + GIN + RRF}]{\text{Recall}} \text{Candidates } (K = 20) \xrightarrow[\text{Cross-Encoder}]{\text{Precision}} \text{Top Context } (M = 5)$$

### Candidate Pool Sizing (`candidate_k` vs `top_k`)
- If a client requests `top_k = 5`, `HybridRetriever` generates `candidate_k = 20` candidates via RRF.
- The cross-encoder jointly scores all 20 pairs in batched inference (`batch_size = 16`).
- Results are sorted and truncated to the requested `top_k = 5`.
- If a client requests `top_k = 25`, `candidate_k` automatically promotes to 25 to guarantee the candidate pool is never smaller than the requested final context.

---

## 6. Deterministic Tie-Breaking & Provenance Preservation

### Deterministic Tie-Breaking Hierarchy:
1. **`rerank_score DESC`**: Candidates with higher cross-encoder relevance logits rank first.
2. **`original rrf_score DESC`**: If two chunks receive identical cross-encoder scores, their historical Reciprocal Rank Fusion score determines precedence.
3. **`str(chunk_id) ASC`**: Stable lexicographical UUID sort ensures 100% reproducible ordering.

### Full Provenance Retention:
The reranked result retains complete provenance from all previous retrieval stages:
- `vector_rank` & `lexical_rank`: Original 1-based ranks from initial retrieval.
- `vector_score` & `lexical_score`: Informational raw scores (cosine similarity and `ts_rank_cd`).
- `rrf_score`: Fused hybrid ranking score.
- `rerank_score`: Cross-encoder logit.
- `sources`: Modalities that discovered the chunk (`["vector"]`, `["lexical"]`, or `["vector", "lexical"]`).
- **Zero Vector Leakage**: Embedding arrays are strictly excluded from response models.

---

## 7. Model Lifecycle & Async Thread Safety

To prevent latency spikes and event-loop starvation:
1. **Singleton Lifecycle**: The model is loaded once at startup or on first request via [`get_reranker()`](file:///D:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/app/services/reranking/factory.py) and cached in memory. It is never re-initialized per request.
2. **Worker Thread Execution**: Cross-encoder forward passes are CPU-bound synchronous computations. They are offloaded to an asynchronous worker thread using `asyncio.to_thread(self._predict_sync, pairs, batch_size)`. This guarantees that the FastAPI async event loop is never blocked during inference.
3. **Structured Failure Handling**: Model loading or inference exceptions are wrapped in `RerankingError` (HTTP 500) with diagnostic metadata, preventing silent failures.

---

## 8. Configuration Reference

All reranker settings are managed via [`app.core.config.Settings`](file:///D:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/app/core/config.py):

| Environment Variable | Default Value | Description |
| :--- | :--- | :--- |
| `RERANKER_ENABLED` | `true` | Enables or disables cross-encoder reranking |
| `RERANKER_PROVIDER` | `cross-encoder` | Provider implementation (`cross-encoder` or `mock`) |
| `RERANKER_MODEL_NAME` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Hugging Face cross-encoder model identifier |
| `RERANKER_TOP_K` | `5` | Default number of reranked candidates returned |
| `RERANKER_CANDIDATE_K` | `20` | Default number of candidates retrieved from hybrid search |
| `RERANKER_BATCH_SIZE` | `16` | Batch size for cross-encoder inference passes |
| `RERANKER_MAX_LENGTH` | `512` | Maximum token sequence length for (query, passage) pairs |
| `RERANKER_DEVICE` | `cpu` | Computation device (`cpu`, `cuda`, or `auto`) |

---

## 9. API Reference

### `POST /api/v1/search/reranked`

#### Request Payload ([`RerankedSearchRequest`](file:///D:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/app/schemas/retrieval.py)):
```json
{
  "query": "How does PostgreSQL HNSW indexing work?",
  "top_k": 5,
  "candidate_k": 20,
  "document_id": null
}
```

#### Response Payload ([`RerankedSearchResponse`](file:///D:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/app/schemas/retrieval.py)):
```json
{
  "query": "How does PostgreSQL HNSW indexing work?",
  "total_results": 5,
  "results": [
    {
      "chunk_id": "c1f7a4d2-7c39-4f77-a3f2-1b6c7a9e2d14",
      "document_id": "d8e3b1c4-1a2f-4e5c-9d6b-3f7a1c5e9a2b",
      "document_filename": "database_internals.pdf",
      "content": "Hierarchical Navigable Small World graphs optimize approximate nearest neighbor search...",
      "text": "Hierarchical Navigable Small World graphs optimize approximate nearest neighbor search...",
      "page_number": 4,
      "chunk_index": 12,
      "token_count": 210,
      "score": 4.8214,
      "rerank_score": 4.8214,
      "rrf_score": 0.032522,
      "vector_rank": 1,
      "lexical_rank": 2,
      "vector_score": 0.9124,
      "lexical_score": 0.4581,
      "sources": ["vector", "lexical"],
      "metadata": { "section": "Index Structures" }
    }
  ],
  "latency_ms": 249.56,
  "hybrid_latency_ms": 60.10,
  "reranker_latency_ms": 189.46,
  "candidate_count": 20
}
```

---

## 10. Empirical Performance Benchmark

Benchmarks were conducted over 5 iterations with `cross-encoder/ms-marco-MiniLM-L-6-v2` on CPU (`batch_size = 16`, query length = 12 words, passage length = ~22 words):

| Candidate Pool Size ($K$) | Hybrid Retrieval Latency (mean / p50 / p95) | Cross-Encoder Reranker Latency (mean / p50 / p95) | Total Reranked Latency (mean / p50 / p95) |
| :--- | :--- | :--- | :--- |
| **5 Candidates** | 59.11 ms / 56.84 ms / 66.13 ms | **54.21 ms / 51.38 ms / 61.42 ms** | 113.34 ms / 109.94 ms / 126.34 ms |
| **10 Candidates** | 58.85 ms / 59.39 ms / 64.38 ms | **79.19 ms / 79.41 ms / 86.87 ms** | 138.05 ms / 142.63 ms / 143.67 ms |
| **20 Candidates (Default)** | 60.10 ms / 59.33 ms / 62.94 ms | **189.46 ms / 174.25 ms / 230.30 ms** | 249.56 ms / 231.94 ms / 292.71 ms |
| **50 Candidates** | 65.31 ms / 57.79 ms / 86.01 ms | **322.88 ms / 307.45 ms / 357.04 ms** | 388.20 ms / 373.45 ms / 432.65 ms |

### Architectural Takeaways:
1. **Bounded Latency Scaling**: Cross-encoder inference scales sub-linearly with candidate count due to batching (16 pairs per batch). Reranking 20 candidates adds ~189 ms on CPU, well within enterprise web response budgets (< 500 ms).
2. **Candidate Pool Optimization**: Setting `candidate_k = 20` delivers the optimal trade-off between recall depth and reranking latency.
3. **Telemetry Precision**: Exposing `hybrid_latency_ms` and `reranker_latency_ms` isolates the exact performance cost of precision reranking in production telemetry.

---

## 11. Known Limitations & Phase Boundaries

1. **Computational Cost**: Cross-encoder inference requires full transformer forward passes over candidate pairs, making it ~10x more computationally expensive than bi-encoder vector similarity.
2. **Domain Adaptation**: `ms-marco-MiniLM-L-6-v2` is pretrained on open-domain web passages. While it generalizes well, it is not fine-tuned on internal corporate documentation.
3. **Fixed Sequence Window**: Texts exceeding 512 subword tokens are truncated by the tokenizer.
4. **No LLM Generation Yet**: Phase 7 stops strictly at candidate reranking. Answer synthesis, grounding contracts, and refusal logic are implemented in **Phase 8**.

