# Semantic Vector Retrieval Architecture & Specification

## 1. Overview & Objective

The **Semantic Vector Retrieval** subsystem forms the primary dense retrieval stage of the Enterprise RAG Knowledge Assistant. It maps unstructured natural language queries into the dense vector space established in Phase 3, queries indexed document chunks in PostgreSQL via **pgvector**, and returns the most semantically relevant evidence chunks ranked by cosine similarity.

```
                              RETRIEVAL PIPELINE

     User Search Query ("What is the refund policy?")
                            │
                            ▼
     ┌───────────────────────────────────────────────┐
     │           Input Validation & Sanitization     │
     │      (Length check, empty guard, top_k clamp) │
     └──────────────────────┬────────────────────────┘
                            │
                            ▼
     ┌───────────────────────────────────────────────┐
     │        Dense Query Embedding Generation       │
     │     (all-MiniLM-L6-v2, 384-dim, L2-normalized)│
     └──────────────────────┬────────────────────────┘
                            │ Query Vector [384 floats]
                            ▼
     ┌───────────────────────────────────────────────┐
     │       PostgreSQL + pgvector Vector Search     │
     │    ORDER BY document_chunks.embedding <=> $1  │
     │       Utilizing HNSW Index (Cosine Ops)       │
     │      Optional: WHERE document_id = $doc_id    │
     │      Optional: WHERE distance <= $max_dist    │
     │                  LIMIT $top_k                 │
     └──────────────────────┬────────────────────────┘
                            │ Top-K Candidate Rows
                            ▼
     ┌───────────────────────────────────────────────┐
     │          Candidate Mapping & Scoring          │
     │     distance = pgvector <=>                   │
     │     score = 1.0 - distance                    │
     │     Metadata, page number, filename attached  │
     └──────────────────────┬────────────────────────┘
                            │
                            ▼
                 VectorSearchResponse
          (Ranked Candidates + Latency Telemetry)
```

---

## 2. Query Embedding Pipeline

Semantic retrieval requires strict symmetry between chunk embeddings and query embeddings. Any divergence in tokenization, model weights, or vector normalization compromises distance metrics and recall.

- **Model**: `sentence-transformers/all-MiniLM-L6-v2`
- **Output Dimensionality**: 384 dimensions (dynamically discovered and verified)
- **Normalization**: $L_2$ unit normalization ($\|v\|_2 = 1.0$).
- **Lifecycle**: The model weights remain cached in memory as a singleton via `get_embedding_provider()`. Query encoding runs non-blockingly inside `asyncio.to_thread` to maintain high event loop throughput.

---

## 3. Distance Metrics & Scoring Conventions

PostgreSQL's `pgvector` extension defines three distance operators. For normalized text embeddings, our architecture standardizes on **Cosine Distance** (`<=>`):

$$\text{Cosine Distance}(u, v) = 1.0 - \frac{u \cdot v}{\|u\|_2 \|v\|_2}$$

Because both document chunk embeddings and query embeddings are strictly $L_2$-normalized:

$$\|u\|_2 = 1.0, \quad \|v\|_2 = 1.0 \implies \text{Cosine Distance}(u, v) = 1.0 - (u \cdot v)$$

### Score Definitions

| Metric | Property Name | Range | Interpretation |
| :--- | :--- | :--- | :--- |
| **Cosine Distance** | `distance` | $[0.0, 2.0]$ | $0.0$ indicates identical vectors. Higher values denote increasing angular divergence. |
| **Cosine Similarity** | `score` | $[-1.0, 1.0]$ | Derived as $\text{score} = 1.0 - \text{distance}$. Higher is better ($1.0$ is identical, $0.0$ is orthogonal). |

Downstream consumers, rerankers, and API clients evaluate relevance using `score`, where higher values denote greater semantic proximity. Raw distance is also provided for diagnostics.

---

## 4. Database Query Architecture & HNSW Indexing

### 4.1 Native PostgreSQL Query
In production environments running PostgreSQL 16 with pgvector, the retrieval engine issues the following parameterized query:

```sql
SELECT 
    document_chunks.id AS chunk_id,
    document_chunks.document_id AS document_id,
    documents.filename AS document_filename,
    document_chunks.content AS content,
    document_chunks.page_number AS page_number,
    document_chunks.chunk_index AS chunk_index,
    document_chunks.token_count AS token_count,
    document_chunks.chunk_metadata AS chunk_metadata,
    (document_chunks.embedding <=> :query_vector) AS distance
FROM document_chunks
JOIN documents ON document_chunks.document_id = documents.id
WHERE document_chunks.embedding IS NOT NULL
  AND (:document_id IS NULL OR document_chunks.document_id = :document_id)
  AND (:max_distance IS NULL OR (document_chunks.embedding <=> :query_vector) <= :max_distance)
ORDER BY (document_chunks.embedding <=> :query_vector) ASC
LIMIT :top_k;
```

### 4.2 HNSW Index Activation
In Phase 3, we created the following HNSW index:

```sql
CREATE INDEX ix_chunks_embedding_hnsw 
ON document_chunks 
USING hnsw (embedding vector_cosine_ops) 
WITH (m = 16, ef_construction = 64);
```

By expressing the query ordering as `ORDER BY (document_chunks.embedding <=> :query_vector) ASC`, the PostgreSQL query planner matches the `vector_cosine_ops` operator class, performing an approximate nearest neighbors (ANN) index scan rather than a full sequential scan.

### 4.3 Dual-Dialect Support for Zero-Dependency CI/CD
To enable fast in-memory testing without requiring a live PostgreSQL container during unit testing, `VectorRetriever` inspects the active session dialect:
- **`postgresql`**: Executes the native pgvector `<=>` index scan in the database engine.
- **`sqlite` (fallback)**: Loads candidate chunks, calculates exact cosine distance in Python using NumPy, applies threshold filtering, and sorts candidates to yield identical ranking semantics.

---

## 5. Candidate Filtering & Threshold Mechanics

### 5.1 Top-K Clamping
- `top_k` controls the maximum candidate count returned.
- Clamped between $1 \le \text{top\_k} \le 100$ (default: `5`).
- Uncontrolled, unbounded result retrieval is rejected with HTTP 422 / 400.

### 5.2 Document-Level Scoping
- Optional `document_id: Optional[UUID]` parameter allows filtering search within a specific ingested document or searching globally across the entire corpus.

### 5.3 Similarity Thresholding
- Optional `min_similarity: Optional[float]` parameter allows filtering out candidates whose semantic similarity falls below a specified floor.
- In database queries, this maps to $\text{distance} \le 1.0 - \text{min\_similarity}$.
- By default, `min_similarity` is disabled (`None`). Optimal threshold values will be determined empirically in Phase 10 (Evaluation) rather than hardcoded arbitrarily.

---

## 6. API Specification

### Endpoint 1: Dedicated Vector Search
`POST /api/v1/search/vector`

### Endpoint 2: Primary Search Interface
`POST /api/v1/search`

#### Request Payload
```json
{
  "query": "How does enterprise RAG work with pgvector?",
  "top_k": 3,
  "document_id": null,
  "min_similarity": null
}
```

#### Response Payload (HTTP 200 OK)
```json
{
  "query": "How does enterprise RAG work with pgvector?",
  "total_results": 1,
  "results": [
    {
      "chunk_id": "c1f762f2-f831-4828-971c-7fbe06fbf4a5",
      "document_id": "84318c50-b0bb-41f2-ba2c-29ea02ad67d9",
      "document_filename": "ai_systems.pdf",
      "content": "Enterprise RAG knowledge assistants leverage dense vector retrieval and pgvector embeddings to retrieve authoritative context and ground language models.",
      "text": "Enterprise RAG knowledge assistants leverage dense vector retrieval and pgvector embeddings to retrieve authoritative context and ground language models.",
      "page_number": 1,
      "chunk_index": 0,
      "token_count": 25,
      "score": 0.884120,
      "distance": 0.115880,
      "metadata": {
        "section": "RAG Overview"
      }
    }
  ],
  "latency_ms": 48.22,
  "query_embedding_latency_ms": 13.50,
  "database_latency_ms": 34.72
}
```

*Note: Raw embedding vector arrays are strictly excluded from API responses to prevent information leakage and reduce payload bandwidth.*

---

## 7. Empirical Performance Baseline

Benchmarked locally across 25 queries over 100 indexed document chunks (CPU execution, Python 3.12, PyTorch 2.15, `all-MiniLM-L6-v2`):

| Metric | Mean Latency | Median (P50) | 95th Percentile (P95) | Min Latency | Max Latency |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Query Embedding** | 14.09 ms | 13.37 ms | 20.44 ms | 9.51 ms | 20.66 ms |
| **Database Retrieval** | 34.99 ms | 34.39 ms | 40.15 ms | 29.22 ms | 40.96 ms |
| **Total Search Latency** | 49.10 ms | 47.87 ms | 59.66 ms | 42.05 ms | 60.84 ms |

---

## 8. Limitations & Next Steps

1. **Vocabulary Mismatch / Rare Entities**: Dense semantic retrieval operates in conceptual embedding space. Queries with exact acronyms, part numbers, or rare lexical strings (e.g. `CVE-2024-3094`, error code `ERR_0x8004`) can suffer from vocabulary mismatch.
2. **Upcoming Phase 5 (Sparse Lexical Retrieval)**: Will implement PostgreSQL native full-text search (`tsvector` / `tsquery`) to capture exact keyword matches, establishing the second leg of the hybrid retrieval architecture.
3. **Upcoming Phase 6 (Hybrid Retrieval + RRF)**: Will fuse dense vector rankings and sparse lexical rankings using Reciprocal Rank Fusion.
