# Phase 10 — Enterprise RAG Evaluation Framework

## 1. Overview & Objectives

The **Enterprise RAG Evaluation Framework** provides an automated, multi-metric evaluation and regression testing system for the Enterprise RAG Knowledge Assistant. Rather than relying on superficial end-to-end heuristics or subjective human impressions, this framework measures each layer of the RAG pipeline:

1. **Retrieval Layer**: Recall@K, Precision@K, Hit Rate@K, Mean Reciprocal Rank (MRR), and Normalized Discounted Cumulative Gain (NDCG@K).
2. **Context Relevance**: Substantive token overlap between retrieved context and the user query.
3. **Evidence Grounding & Faithfulness**: Claim-level verification derived directly from the Phase 9 verification orchestrator (`grounded_claim_ratio`, `unsupported_claim_ratio`, `refusal_accuracy`, `contradiction_detection_rate`).
4. **Citation Validity & Coverage**: Deterministic validation of inline citation markers against retrieved evidence chunks (`citation_coverage`, `citation_validity`, `invalid_citation_rate`).
5. **Answer Quality**: Exact match on factual tokens, token-level F1 lexical similarity, and semantic embedding cosine similarity.
6. **Execution Latency**: Detailed percentile distributions (Mean, Median/P50, P95, P99) broken down across retrieval, generation, and verification stages.
7. **Regression Guardrails**: Automated threshold assertions and baseline delta comparisons with configurable tolerance to block quality degradations in CI.
8. **Strategy Ablations**: Comparative evaluation across Vector-only, Lexical-only, Hybrid (RRF), and Cross-Encoder Reranked pipelines.

```
                              EVALUATION PIPELINE ARCHITECTURE
                              
  ┌────────────────────────────────────────────────────────────────────────┐
  │              Evaluation Dataset (rag_eval_v1.jsonl)                    │
  │  (Factual, Technical, Multi-hop, Comparison, Refusal, Contradiction)  │
  └───────────────────────────────────┬────────────────────────────────────┘
                                      │
                                      ▼
                        ┌───────────────────────────┐
                        │     Evaluation Runner     │
                        └─────────────┬─────────────┘
                                      │
            ┌─────────────────────────┼─────────────────────────┐
            │ (Strategy Selection)    │ (Execution Mode)        │ (Telemetry)
            ▼                         ▼                         ▼
   ┌─────────────────┐       ┌─────────────────┐       ┌─────────────────┐
   │    Retrieval    │       │   Generation    │       │  Verification   │
   │ - Vector        │       │ - Context Build │       │ - Extraction    │
   │ - Lexical       │  ──▶  │ - LLM Provider  │  ──▶  │ - Evidence Map  │
   │ - Hybrid (RRF)  │       │ - Short-Circuit │       │ - Citations     │
   │ - Reranked      │       │ - Refusal       │       │ - Contradiction │
   └─────────────────┘       └─────────────────┘       └─────────────────┘
            │                         │                         │
            └─────────────────────────┼─────────────────────────┘
                                      ▼
                        ┌───────────────────────────┐
                        │  Deterministic Evaluator  │
                        │  + Optional LLM Judge     │
                        └─────────────┬─────────────┘
                                      ▼
                        ┌───────────────────────────┐
                        │    Regression Checker     │
                        │    & Report Generator     │
                        └─────────────┬─────────────┘
                                      │
            ┌─────────────────────────┴─────────────────────────┐
            ▼                                                   ▼
┌───────────────────────────────┐               ┌───────────────────────────────┐
│  Machine-Readable JSON Report │               │  Human-Readable Markdown Doc  │
│  evaluation/reports/*.json    │               │  evaluation/reports/*.md      │
└───────────────────────────────┘               └───────────────────────────────┘
```

---

## 2. Evaluation Dataset Architecture & Schema

The evaluation suite utilizes version-controlled JSONL datasets stored in `evaluation/datasets/`. The initial release, `rag_eval_v1.jsonl`, comprises 24 evaluation cases spanning 9 query categories.

### 2.1 Dataset Schema (`app/evaluation/schemas.py`)

Each case is validated through Pydantic `EvaluationCase`:

| Field | Type | Description |
| :--- | :--- | :--- |
| `case_id` | `str` | Unique case identifier (e.g., `rag-001`, `rag-0011`). |
| `case_type` | `CaseType` | Enum: `factual`, `technical`, `multi_hop`, `exact_match`, `comparison`, `unsupported`, `ambiguous`, `contradictory`, `scoped`. |
| `question` | `str` | User query prompt (sanitized, non-empty). |
| `expected_answer` | `Optional[str]` | Canonical short answer for exact match evaluation. |
| `reference_answer` | `Optional[str]` | Authoritative prose reference for lexical and semantic overlap. |
| `relevant_chunk_ids` | `List[str]` | Ground-truth chunk UUIDs considered relevant. |
| `relevant_document_ids`| `List[str]` | Target document identifiers containing relevant evidence. |
| `relevant_keywords` | `List[str]` | Substantive domain tokens required in retrieved evidence. |
| `is_refusal_expected` | `bool` | Flag indicating query lacks corpus evidence and must be refused. |
| `is_contradiction_expected`| `bool` | Flag indicating corpus documents contain conflicting statements. |
| `document_id_scope` | `Optional[UUID]` | Document UUID constraint for evaluating scope enforcement. |
| `category` | `Optional[str]` | Domain taxonomy tag (e.g., `architecture`, `policy`, `security`). |
| `metadata` | `Dict[str, Any]` | Extensible metadata dictionary for downstream filtering. |

### 2.2 Case Typology Distribution

1. **Factual**: Direct single-assertion queries regarding architectural standards.
2. **Technical**: Queries requiring exact technical terminology (e.g., `pgvector`, `HNSW`, `all-MiniLM-L6-v2`).
3. **Multi-Hop**: Questions requiring aggregation of separate evidence chunks across documents.
4. **Exact Match**: Queries with unambiguous canonical targets (e.g., vector embedding dimensions = `384`).
5. **Comparison**: Queries contrasting two subsystems or architectural configurations.
6. **Negative / Unsupported**: Queries regarding unindexed technologies (Redis, Kafka, MongoDB) where the model must refuse.
7. **Ambiguous**: Underspecified queries testing retrieval breadth.
8. **Contradictory**: Scenarios where two indexed documents make mutually incompatible factual claims.
9. **Scope-Restricted**: Queries restricted to a specific document ID where retrieval must not leak external chunks.

---

## 3. Metric Definitions & Formulas

### 3.1 Information Retrieval Metrics (`app/evaluation/metrics/retrieval.py`)

Given retrieved candidates at ranks $1 \dots K$ ($R_K$) and relevant gold targets ($G$):

- **Recall@K**:
  $$\text{Recall@K} = \frac{|R_K \cap G|}{|G|}$$
  Measures the fraction of relevant evidence retrieved within the top $K$ positions.

- **Precision@K**:
  $$\text{Precision@K} = \frac{|R_K \cap G|}{K}$$
  Measures the density of relevant chunks within the top $K$ positions, bounded to $[0.0, 1.0]$ with redundant hit deduplication.

- **Hit Rate@K**:
  $$\text{Hit Rate@K} = \begin{cases} 1.0 & \text{if } |R_K \cap G| > 0 \\ 0.0 & \text{otherwise} \end{cases}$$

- **Mean Reciprocal Rank (MRR)**:
  $$\text{MRR} = \frac{1}{\text{rank}_{\text{first}}}$$
  Where $\text{rank}_{\text{first}}$ is the position of the first relevant chunk in $R$. If no hit exists, $\text{MRR} = 0.0$.

- **Normalized Discounted Cumulative Gain (NDCG@K)**:
  $$\text{DCG@K} = \sum_{i=1}^{K} \frac{2^{\text{rel}_i} - 1}{\log_2(i + 1)}, \quad \text{NDCG@K} = \frac{\text{DCG@K}}{\text{IDCG@K}}$$
  Evaluates ranking quality with logarithmic position discount. Target deduplication ensures redundant chunk hits cannot inflate DCG above IDCG.

### 3.2 Context Relevance Metric (`app/evaluation/metrics/context.py`)

- **`context_relevance_lexical`**:
  Calculates the proportion of query substantive keywords present within the retrieved context chunks. Bounded in $[0.0, 1.0]$.

### 3.3 Evidence Grounding & Faithfulness (`app/evaluation/metrics/grounding.py`)

Grounding metrics are derived directly from the Phase 9 claim verification engine:

- **Grounded Claim Ratio**:
  $$\frac{\text{Count}(\text{Supported Claims})}{\text{Total Evaluated Claims}}$$
- **Partial Claim Ratio**:
  $$\frac{\text{Count}(\text{Partially Supported Claims})}{\text{Total Evaluated Claims}}$$
- **Unsupported Claim Ratio**:
  $$\frac{\text{Count}(\text{Unsupported Claims})}{\text{Total Evaluated Claims}}$$
- **Refusal Accuracy**:
  $$\begin{cases} 1.0 & \text{if } \text{refusal expected and actual refusal occurred} \\ 0.0 & \text{if } \text{refusal expected but answer generated} \\ \text{None} & \text{if } \text{refusal not expected} \end{cases}$$
- **Contradiction Detection Rate**:
  $$\begin{cases} 1.0 & \text{if } \text{contradiction expected and flagged} \\ 0.0 & \text{if } \text{contradiction expected but missed} \\ \text{None} & \text{if } \text{contradiction not expected} \end{cases}$$

### 3.4 Citation Metrics (`app/evaluation/metrics/citation.py`)

- **Citation Coverage**: Ratio of claims backed by verified citations over total claims.
- **Citation Validity**: Ratio of citation markers that match actual retrieved sources $[S1 \dots SN]$ over total cited markers.
- **Invalid Citation Rate**: Ratio of hallucinated citation markers (e.g., $[S99]$ when only $[S1, S2]$ were provided).

### 3.5 Answer Relevance Metrics (`app/evaluation/metrics/answer.py`)

- **Exact Match (EM)**: Normalizes casing and punctuation, returning $1.0$ if expected token appears in the predicted answer.
- **Lexical Answer Similarity**: Word token F1 score measuring precision and recall overlap against the reference answer.
- **Semantic Answer Similarity**: Cosine similarity between sentence-transformer embeddings of generated answer and reference answer:
  $$\text{sim}(\vec{u}, \vec{v}) = \frac{\vec{u} \cdot \vec{v}}{\|\vec{u}\| \|\vec{v}\|}$$
- **Scope Compliance**: Verifies whether all retrieved and cited sources strictly match the designated document UUID scope.

---

## 4. Empirical Retrieval Strategy Ablation Study

To evaluate the impact of each retrieval stage, an empirical ablation benchmark was conducted across all 24 evaluation cases under identical hardware and corpus conditions.

### 4.1 Measured Comparison Matrix

| Retrieval Strategy | Recall@5 | Hit Rate@5 | MRR | NDCG@5 | Retrieval Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Sparse Lexical Only (GIN)** | `0.3646` | `0.7917` | `0.7917` | `0.4601` | **`4.09 ms`** |
| **Dense Semantic Vector Only** | `0.3993` | `0.8750` | `0.8542` | `0.4980` | `26.28 ms` |
| **Hybrid (Vector + Lexical RRF)** | `0.3993` | `0.8750` | `0.8333` | `0.4885` | `25.46 ms` |
| **Hybrid + Cross-Encoder Reranked** | `0.3993` | `0.8750` | **`0.8750`** | **`0.5052`** | `175.93 ms` |

### 4.2 Engineering Analysis & Findings

1. **Lexical Efficiency vs Semantic Recall**: PostgreSQL full-text search is exceptionally fast ($4.09\text{ ms}$), but exhibits the lowest Hit Rate ($0.7917$) and NDCG ($0.4601$) because it cannot bridge vocabulary mismatch or conceptual paraphrasing.
2. **Dense Vector Robustness**: Dense vector retrieval improves Hit Rate to $0.8750$ and MRR to $0.8542$ at an acceptable $26.28\text{ ms}$ latency budget.
3. **Cross-Encoder Precision**: The two-stage pipeline with Cross-Encoder reranking (`ms-marco-MiniLM-L-6-v2`) achieves the highest MRR ($0.8750$) and NDCG@5 ($0.5052$), placing the most relevant evidence chunks in the topmost ranks. The compute cost ($175.93\text{ ms}$) represents the expected trade-off for full bidirectional cross-attention across candidate pairs.

---

## 5. Regression Guardrails & Quality Gates

The framework implements regression checking (`app/evaluation/regression.py`) with configurable quality thresholds managed in `app/core/config.py`:

```env
EVAL_MIN_RECALL_AT_5=0.70
EVAL_MIN_HIT_RATE_AT_5=0.85
EVAL_MIN_GROUNDED_CLAIM_RATIO=0.80
EVAL_MAX_UNSUPPORTED_CLAIM_RATIO=0.15
EVAL_MAX_INVALID_CITATION_RATE=0.05
EVAL_MAX_P95_LATENCY_MS=5000.0
EVAL_TOLERANCE=0.05
```

### 5.1 Baseline Delta Comparison

When evaluating against an existing baseline report, `RegressionChecker.compare_baselines` computes deltas for every metric. If a higher-is-better metric drops by more than `EVAL_TOLERANCE` ($5\%$), or a lower-is-better metric increases by more than tolerance, the run is flagged as a regression with an exit code of `1`.

---

## 6. CLI Usage & Automated Reporting

The runner is executable as a standalone module:

```bash
# Full evaluation run against dataset v1
python -m app.evaluation.runner --dataset v1 --mode full --output-dir evaluation/reports

# Fast retrieval-only evaluation with hybrid strategy
python -m app.evaluation.runner --dataset v1 --mode retrieval_only --strategy hybrid

# CI regression run exiting non-zero on failure
python -m app.evaluation.runner --dataset v1 --mode full --regression
```

### 6.1 Report Artifacts

Every run automatically writes two timestamped artifacts to `evaluation/reports/`:
- **JSON Report (`rag_eval_v1_eval-<id>_<timestamp>.json`)**: Complete machine-readable payload containing configuration, per-case logs, individual metric dicts, and regression checks.
- **Markdown Report (`rag_eval_v1_eval-<id>_<timestamp>.md`)**: Formatted human-readable audit summary including executive overview, category breakdowns, and diagnostic failure logs.

---

## 7. Known Limitations

1. **Synthetic Offline LLM Provider**: During unit and CI runs without a live Ollama daemon, generation metrics reflect the deterministic `MockLLMProvider`. Production benchmarking requires live Ollama or OpenAI endpoints.
2. **In-Memory SQLite Vector Emulation**: Offline unit test runners use SQLite with cosine distance emulation. Production evaluations run directly against PostgreSQL 16 with native pgvector HNSW indexing.
3. **Chunk-Level Ground Truth Granularity**: Certain multi-hop queries currently rely on document-level relevance fallbacks when chunk boundaries shift between ingestion runs.

