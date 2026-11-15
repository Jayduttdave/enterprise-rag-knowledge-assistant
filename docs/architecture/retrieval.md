# Retrieval Architecture & Search Engineering
## Enterprise RAG Knowledge Assistant

---

## 1. Retrieval Strategy Overview

The **Enterprise RAG Knowledge Assistant** implements a multi-stage, precision-engineered retrieval pipeline designed to balance semantic recall, keyword precision, rank stability, and computational latency. 

Rather than relying on dense vector search alone (which frequently fails on exact serial numbers, acronyms, or specific technical jargon), or relying exclusively on lexical full-text search (which cannot bridge vocabulary mismatch or conceptual paraphrasing), the system unites both paradigms through **Reciprocal Rank Fusion (RRF)** and refines the candidate pool using **Cross-Encoder Precision Reranking**.

```text
Natural Language Query
       │
       ├───▶ [Dense Semantic Vector Search] ───▶ pgvector HNSW Index (Cosine Distance <=>)
       │
       └───▶ [Sparse Lexical Full-Text Search] ─▶ PostgreSQL GIN Index (tsvector / ts_rank_cd)
                               │
                               ▼
                   [Reciprocal Rank Fusion] ───▶ Rank Merging with Constant k = 60
                               │
                               ▼
               [Deep Candidate Pool (k = 20)]
                               │
                               ▼
               [Cross-Encoder Reranker] ───────▶ Joint Self-Attention (ms-marco-MiniLM-L-6-v2)
                               │
                               ▼
               [Final Top-k Context (k = 5)] ──▶ Grounded Generation Context Window
```

---

## 2. Dense Semantic Retrieval

### 2.1 Model & Embedding Architecture
- **Embedding Model**: `sentence-transformers/all-MiniLM-L6-v2`
- **Embedding Dimension**: `384` floating-point dimensions.
- **Max Sequence Length**: `256` tokens.
- **Normalization**: L2 normalized embeddings generated on multi-threaded CPU workers.
- **Provider Abstraction**: Implemented via `BaseEmbeddingProvider` with concrete implementations:
  - `SentenceTransformerEmbeddingProvider` (production multi-core CPU inference via PyTorch).
  - `MockEmbeddingProvider` (deterministic hash-seeded pseudo-embeddings for zero-dependency unit tests).

### 2.2 PostgreSQL pgvector Integration & HNSW Indexing
Vectors are stored in PostgreSQL 16 using the official `pgvector` extension:
```sql
ALTER TABLE document_chunks ADD COLUMN embedding vector(384);
```
- **Distance Metric**: Cosine distance via the `<=>` operator:
  $$\text{distance} = 1 - \frac{u \cdot v}{\|u\|_2 \|v\|_2}$$
  $$\text{score} = 1.0 - \text{distance}$$
- **HNSW Index Parameters**:
  An in-memory Hierarchical Navigable Small World (HNSW) index is created over the chunks table:
  ```sql
  CREATE INDEX ix_chunks_embedding_hnsw 
  ON document_chunks 
  USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);
  ```
  - `m = 16`: Number of bidirectional links established per node at each layer of the graph.
  - `ef_construction = 64`: Size of the dynamic candidate list during graph construction.
  - `hnsw.ef_search = 40`: Dynamic candidate list evaluated during index queries.

---

## 3. Sparse Lexical Retrieval

### 3.1 PostgreSQL Native Full-Text Search
> **IMPORTANT ARCHITECTURAL NOTE**:  
> The lexical search subsystem uses **PostgreSQL Full-Text Search** via `tsvector`, Generalized Inverted Index (`GIN`), `websearch_to_tsquery`, and `ts_rank_cd`.  
> It does **NOT** use Lucene BM25 or Elasticsearch.

### 3.2 Indexing & Querying Mechanics
- **Text Vectorization**: Chunk text is indexed using PostgreSQL's `english` text search configuration:
  ```sql
  ALTER TABLE document_chunks ADD COLUMN tsv_content tsvector;
  CREATE INDEX ix_chunks_tsv_content ON document_chunks USING gin (tsv_content);
  ```
- **Safe Query Parsing**: User queries are transformed using `websearch_to_tsquery`:
  ```sql
  func.websearch_to_tsquery('english', clean_query)
  ```
  This operator safely handles unquoted terms, explicit quotes for exact phrase matching, and minus (`-`) for term exclusion without raising SQL syntax errors.
- **Cover-Density Ranking (`ts_rank_cd`)**:
  Relevance scoring uses cover density ranking, which accounts for the proximity of matching terms rather than raw term frequency alone:
  $$\text{rank\_expr} = \text{ts\_rank\_cd}(DocumentChunk.tsv\_content, ts\_query)$$

---

## 4. Hybrid Retrieval & Reciprocal Rank Fusion (RRF)

### 4.1 Why Rank Fusion is Necessary
Dense vector similarity produces a bounded cosine score in $[-1.0, 1.0]$, whereas PostgreSQL `ts_rank_cd` produces an unbounded cover-density score $\in [0.0, \infty)$. 

Because these score distributions have entirely different scales, shapes, and variance properties, **they cannot be directly added or linearly normalized without extreme calibration instability**.

### 4.2 The RRF Formula
The system resolves this by applying **Reciprocal Rank Fusion** (Cormack et al., SIGIR 2009), a robust, score-agnostic rank combination algorithm:
$$RRF(d) = \sum_{m \in M} \frac{1}{k + r_m(d)}$$

Where:
- $M = \{\text{dense\_vector}, \text{sparse\_lexical}\}$ is the set of retrieval systems.
- $r_m(d)$ is the 1-based rank position of chunk $d$ in retrieval system $m$.
- $k = 60$ is the standard smoothing constant (configurable via `RRF_K`).

A chunk retrieved at rank 1 by vector search and rank 3 by lexical search receives:
$$RRF = \frac{1}{60 + 1} + \frac{1}{60 + 3} = \frac{1}{61} + \frac{1}{63} \approx 0.01639 + 0.01587 = 0.03226$$

---

## 5. Cross-Encoder Precision Reranking

### 5.1 Architecture & Model Selection
While bi-encoders (`all-MiniLM-L6-v2`) encode query and document independently (allowing pre-computed vector indexing), they cannot capture fine-grained cross-token interactions between query terms and document passages.

To maximize precision at the top ranks, the system incorporates a **Cross-Encoder Reranker**:
- **Model**: `cross-encoder/ms-marco-MiniLM-L-6-v2`
- **Max Length**: `512` tokens.
- **Mechanism**: The query and chunk text are concatenated with special separation tokens `[CLS] query [SEP] chunk [SEP]` and passed through all 6 transformer layers with full bidirectional self-attention.
- **Output**: Unbounded relevance logit score reflecting deep contextual alignment.

### 5.2 Two-Stage Candidate Flow & Budgeting
1. **Candidate Retrieval**: Hybrid search retrieves a deep candidate pool of `candidate_k = 20` chunks (configurable, default: 20, max: 100).
2. **Batch Inference**: The cross-encoder evaluates the 20 `(query, chunk)` pairs in a single batched tensor operation in a dedicated thread pool executor (`asyncio.to_thread`).
3. **Deterministic Tie-Breaking**: Candidates are sorted descending by `rerank_score`. In the rare event of identical rerank logits, ties are deterministically resolved by RRF score descending, then chunk index ascending.
4. **Context Truncation**: Only the top `top_k = 5` chunks are forwarded to the context assembler for grounded generation.

### 5.3 Computational Trade-Offs (Ablation Findings)
As verified in Phase 10 empirical benchmarks across 24 test cases:
- **Lexical Only**: Latency `4.09 ms` | Hit Rate `0.7917` | MRR `0.7917` | NDCG@5 `0.4601`
- **Dense Vector Only**: Latency `26.28 ms` | Hit Rate `0.8750` | MRR `0.8542` | NDCG@5 `0.4980`
- **Hybrid (RRF)**: Latency `25.46 ms` | Hit Rate `0.8750` | MRR `0.8333` | NDCG@5 `0.4885`
- **Hybrid + Cross-Encoder Reranked**: Latency `175.93 ms` | Hit Rate `0.8750` | **MRR `0.8750`** | **NDCG@5 `0.5052`**

**Engineering Conclusion**:  
Cross-Encoder reranking significantly improves Mean Reciprocal Rank ($0.8750$) and NDCG@5 ($0.5052$), placing the most relevant evidence chunks in the topmost ranks ($S1$). The additional CPU latency budget ($\sim 150\text{ ms}$) is an intentional engineering trade-off for high-precision enterprise question answering.
