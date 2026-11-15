# Enterprise RAG Knowledge Assistant — Observability & Monitoring Architecture

This document provides a comprehensive reference for the production observability, telemetry, metrics exposition, distributed stage tracing, and security-first redaction subsystem implemented in **Phase 14**.

---

## 1. Observability Architecture & Design Principles

The Observability Subsystem is engineered to provide full operational visibility into every phase of the enterprise RAG lifecycle without introducing third-party SaaS dependencies, security vulnerabilities, or performance degradation.

```text
Incoming Client Request
         │
         ▼
┌────────────────────────────────────────────────────────┐
│               RequestContextMiddleware                 │
│  - Generates / propagates X-Request-ID                 │
│  - Sets async contextvar: current_request_id          │
│  - Tracks total duration & records route metrics       │
└──────────────────────────┬─────────────────────────────┘
                           │
    ┌──────────────────────┼────────────────────────┐
    ▼                      ▼                        ▼
┌──────────────┐   ┌──────────────┐   ┌───────────────────────────┐
│  Structured  │   │  In-Memory   │   │ Bounded Request Trace     │
│ JSON Logging │   │   Metrics    │   │ Ring Buffer (max 100)     │
│  (Redacted)  │   │   Registry   │   │  - Stage latencies        │
│              │   │  (Prometheus)│   │  - Safe RAG metadata      │
└──────────────┘   └───────┬──────┘   └─────────────┬─────────────┘
                           │                        │
                           ▼                        ▼
                   GET /metrics               GET /api/v1/
             (Prometheus Exposition)     observability/telemetry
                                         observability/traces
                                         observability/traces/{id}
```

### Core Design Principles:
1. **Security-First Defense-in-Depth**: Raw vectors (lists of floats $\ge 16$ dimensions), authorization tokens, API keys, passwords, and database credentials are deterministicly scrubbed from logs, metrics, and traces.
2. **Unified ContextVar Correlation**: The `current_request_id` context variable flows transparently across async call stacks, automatically attaching `X-Request-ID` to all internal logs, database errors, and trace items without function signature pollution.
3. **Bounded Memory Overhead**: In-memory ring buffers are strictly capped (default: 100 requests) to guarantee zero memory leaks under 24/7 continuous production traffic.
4. **Zero Metric Cardinality Explosion**: HTTP route metrics normalize dynamic path parameters (e.g. `/api/v1/documents/{document_id}` instead of raw UUIDs) to protect Prometheus time-series indices.
5. **Honest Operational Feedback**: Dashboards strictly distinguish between `LIVE SYSTEM DATA` and `DEMO / FALLBACK DATA`. If live requests equal zero, the system displays an honest empty state rather than fabricated telemetry.

---

## 2. Structured Logging & ContextVar Correlation

All application logs are formatted as single-line JSON records in production or human-readable colored logs in development.

### Standard JSON Log Record Schema:
```json
{
  "timestamp": "2026-11-15T12:05:12.140822Z",
  "level": "INFO",
  "service": "enterprise-rag-assistant",
  "logger": "app.services.generation.rag",
  "event": "generation.completed",
  "message": "Grounded LLM response generated successfully in 148.6ms",
  "module": "rag",
  "line": 184,
  "request_id": "req-9b8c2d1e-4f3a-4821-bc10-82a173d1045a",
  "provider": "ollama",
  "model": "llama3:8b",
  "claims_count": 3,
  "supported_claims": 3,
  "refusal": false
}
```

### ContextVar Request Propagation:
The request ID is managed using Python's native `contextvars`:
```python
# app/observability/tracing.py
import contextvars
from typing import Optional

current_request_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_request_id", default=None
)
```
Any background task, database query, or internal retriever can retrieve the current correlation ID via `get_current_request_id()` or log events via `log_event()`.

---

## 3. Redaction Engine & Security Guardrails

The `SafeLogRedactor` (`app/observability/redaction.py`) guarantees that sensitive customer data and high-dimensional model embeddings never leak into log files or monitoring collectors.

### Redaction Rules:
1. **Sensitive Key Masking**: Any dict key matching `password`, `secret`, `token`, `api_key`, `key`, `authorization`, `cookie`, `credential`, `private`, `bearer` has its value replaced with `"[REDACTED]"`.
2. **Authorization Header Redaction**: HTTP `Authorization: Bearer <token>` or `X-API-Key: <key>` headers are masked as `Bearer [REDACTED]` or `[REDACTED]`.
3. **High-Dimensional Vector Scrubbing**: Numerical vector arrays (e.g., lists of $\ge 16$ floats from `sentence-transformers`) are detected recursively and replaced with:
   ```text
   "<redacted_vector: 384 dimensions>"
   ```
4. **URL / Connection String Sanitization**: Database URIs with embedded credentials (e.g., `postgresql+asyncpg://postgres:secret@host:5432/db`) are automatically masked as `postgresql+asyncpg://postgres:***@host:5432/db`.

---

## 4. Operational Event Taxonomy

The system defines a standardized enumeration of operational events (`EventName` in `app/observability/events.py`):

| Event Name | Domain | Description |
| :--- | :--- | :--- |
| `request.started` | HTTP | Inbound HTTP request received by middleware |
| `request.completed` | HTTP | HTTP request executed and response sent |
| `request.failed` | HTTP | Unhandled exception or 5xx response |
| `retrieval.started` | Retrieval | Search query received by vector, lexical, or hybrid engine |
| `retrieval.completed` | Retrieval | Search candidates retrieved with count and latency |
| `retrieval.zero_results` | Retrieval | Retrieval yielded 0 candidate chunks |
| `reranking.started` | Reranker | Cross-Encoder scoring initiated on candidate pool |
| `reranking.completed` | Reranker | Cross-Encoder scoring finished with final top-K |
| `generation.started` | Generation | Prompt assembly complete; LLM generation initiated |
| `generation.completed` | Generation | LLM answered or refused with grounded citations |
| `verification.completed`| Verification| Claim extraction, citation check, and contradiction audit complete |
| `document.uploaded` | Ingestion | New document received via upload API |
| `document.ingestion.completed` | Ingestion | Text extraction, chunking, and embedding storage complete |
| `document.deleted` | Ingestion | Document and all associated chunks deleted |
| `rate_limit.exceeded` | Security | Inbound IP or client exceeded rate limit threshold |
| `authentication.failed`| Security | Invalid or missing API key on authenticated route |
| `database.connected` | Database | PostgreSQL connection pool successfully verified |
| `database.error` | Database | Database query failure or connection drop |

---

## 5. In-Memory Metrics Registry & Architecture

The application includes a zero-dependency in-memory metrics registry (`app/observability/metrics.py`) providing low-overhead atomic counters, gauges, and latency histograms.

### Metrics Primitives:
- **`Counter`**: Monotonically increasing metric supporting arbitrary string label dimensions.
- **`Gauge`**: Value that can arbitrarily increase or decrease (e.g., `rag_active_requests`, `rag_database_connected`).
- **`Histogram`**: Tracks value distributions using configured exponential buckets (`0.005`, `0.01`, `0.025`, `0.05`, `0.1`, `0.25`, `0.5`, `1.0`, `2.5`, `5.0`, `10.0` seconds) and maintains an empirical sliding reservoir (max 200 samples) for real-time calculation of P50, P90, P95, and P99 percentiles.

---

## 6. Metrics Catalog & Prometheus Exposition Dictionary

The root `GET /metrics` endpoint provides Prometheus text exposition conforming to Prometheus 2.0 standards:

### HTTP Traffic & Latency
- `rag_requests_total{method="POST",route="/api/v1/ask",status="200"}`: Total HTTP requests.
- `rag_request_duration_seconds_bucket{route="/api/v1/ask",le="0.5"}`: Cumulative request latency histogram.
- `rag_request_duration_seconds_sum{route="/api/v1/ask"}`: Total duration sum for average latency.
- `rag_request_duration_seconds_count{route="/api/v1/ask"}`: Total requests counted in latency histogram.
- `rag_active_requests`: Current in-flight requests processed by the server.

### Retrieval Pipeline
- `rag_retrieval_requests_total{strategy="reranked"}`: Total retrieval invocations by strategy (`vector`, `lexical`, `hybrid`, `reranked`).
- `rag_retrieval_duration_seconds_bucket{strategy="reranked",le="0.1"}`: Retrieval stage latency histogram.
- `rag_retrieval_results_total{strategy="reranked"}`: Total chunks returned to caller.
- `rag_retrieval_zero_results_total{strategy="reranked"}`: Number of queries returning 0 chunks.
- `rag_reranking_duration_seconds_bucket{le="0.1"}`: Cross-Encoder ms-marco reranking latency histogram.

### Context Assembly & Generation
- `rag_context_assembly_duration_seconds_bucket{le="0.01"}`: Context window truncation and packing latency.
- `rag_context_chunks`: Number of chunks successfully packed into LLM context window.
- `rag_generation_requests_total{provider="ollama",model="llama3:8b",status="success"}`: LLM generation calls.
- `rag_generation_duration_seconds_bucket{provider="ollama",model="llama3:8b",le="2.5"}`: LLM inference latency.
- `rag_generation_tokens_total{provider="ollama",type="output"}`: Generated tokens (when reported by provider).
- `rag_refusals_total{reason="insufficient_evidence"}`: Total explicit model refusals when context lacks evidence.

### Evidence Verification & Grounding
- `rag_verification_duration_seconds_bucket{le="0.1"}`: Evidence extraction and NLI verification latency.
- `rag_claims_total{status="supported"}`: Count of atomic claims evaluated (`supported`, `unsupported`, `contradicted`).
- `rag_citations_total{valid="true"}`: Count of citations validated against retrieved sources.
- `rag_contradictions_total`: Count of detected factual contradictions across retrieved documents.

### Infrastructure & Security
- `rag_database_connected`: Gauge indicating PostgreSQL connection status (1 = connected, 0 = disconnected).
- `rag_database_duration_seconds_bucket{operation="search",le="0.05"}`: Database query latency.
- `rag_errors_total{component="api",code="RATE_LIMIT_EXCEEDED"}`: Total application errors categorized by code.
- `rag_rate_limit_exceeded_total`: Count of requests blocked by sliding window rate limiter.
- `rag_auth_failures_total`: Count of unauthorized 401 requests blocked by security boundary.

---

## 7. Prometheus Scrape Configuration & Deployment

### Local Docker Prometheus Setup:
Prometheus configuration is stored at `infrastructure/monitoring/prometheus/prometheus.yml`:
```yaml
global:
  scrape_interval: 5s
  evaluation_interval: 5s
  scrape_timeout: 4s

scrape_configs:
  - job_name: "enterprise-rag-api"
    metrics_path: "/metrics"
    scheme: "http"
    static_configs:
      - targets: ["api:8000"]
        labels:
          environment: "production"
          service: "enterprise-rag-assistant"
```

### Running with Docker Compose:
To spin up Prometheus alongside the FastAPI backend and pgvector database:
```bash
docker compose --profile monitoring up -d
```
Prometheus will be available at `http://localhost:9090`.

---

## 8. Bounded Request Trace Ring Buffer

The `TraceBuffer` (`app/observability/tracing.py`) stores the last 100 requests in a thread-safe circular ring buffer.

### Trace Record Structure:
```python
@dataclass
class RequestTrace:
    request_id: str
    method: str
    route: str
    status_code: number
    duration_ms: float
    timestamp: str
    stage_latencies: Dict[str, float]  # retrieval, reranking, context, generation, verification
    rag_metadata: Dict[str, Any]       # provider, model, claims_count, refusal, etc.
    error: Optional[Dict[str, str]]    # code, type, message
```

---

## 9. Observability REST Endpoints

All telemetry endpoints are protected and accessible under `/api/v1/observability/`:

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/metrics` | Prometheus exposition text format for Prometheus/Grafana collectors |
| `GET` | `/api/v1/observability/telemetry` | JSON telemetry snapshot containing uptime, traffic, stage latencies, quality signals, and error counts |
| `GET` | `/api/v1/observability/traces` | Returns the recent request traces from the circular buffer (supports `?limit=N`) |
| `GET` | `/api/v1/observability/traces/{request_id}` | Detailed trace timeline and stage breakdown for a specific request ID |
| `POST` | `/api/v1/observability/reset` | Clears telemetry counters and trace buffer (for testing and staging isolation) |

---

## 10. Frontend System Observability Dashboard

The premium frontend provides a dedicated **System Observability & Monitoring** dashboard accessible at `/observability`:

1. **Header & Mode Indicator**:
   - Displays `LIVE SYSTEM DATA` badge (green pulse) when connected to backend.
   - Automatically falls back to `DEMO / FALLBACK DATA` (amber pulse) when running offline or in demo mode.
   - Auto-refresh toggle (5-second polling interval) and manual refresh controls.
2. **Top KPI Cards**:
   - Total Traffic volume, successful vs failed requests, error rate percentage.
   - Request Latency distribution (P50, P90, P95, P99 milliseconds).
   - PostgreSQL + pgvector operational status and ping latency.
   - Security Guardrails (rate limit breaches and authentication failures).
3. **RAG Pipeline Stage Latency Breakdown**:
   - 5 instrumented cards with visual progress indicators:
     - 1. Candidate Retrieval
     - 2. Cross-Encoder Rerank
     - 3. Context Assembly
     - 4. LLM Generation
     - 5. Claim Verification
4. **RAG Quality Telemetry**:
   - Citation validity rate (percentage of citations pointing to valid retrieved chunks).
   - Supported claim ratio (percentage of claims verified by retrieved evidence).
   - Grounded refusal rate (frequency of honest "insufficient evidence" refusals).
   - Factual contradictions detected across documents.
5. **Retrieval Strategy Breakdown**:
   - Table comparing Vector, Lexical, Hybrid, and Reranked strategies by query volume, zero-result frequency, average yield, and latency percentiles.
6. **Live Request Trace Ring Buffer**:
   - Filterable table by Request ID, HTTP route, or method.
   - Copyable `X-Request-ID`.
   - Interactive slide-over `Drawer` displaying full stage latency waterfall, RAG execution metadata, error details, and formatted raw JSON trace.
7. **Honest Empty State**:
   - Displays a clean empty state with action button if the system has recorded zero operational traffic, preventing misleading metric displays.

---

## 11. Operational Debugging Walkthrough & Troubleshooting Runbook

### Scenario: Investigating a Slow `/api/v1/ask/verified` Request

When a user reports a slow query or an automated alert triggers:

1. **Obtain the Request ID**:
   - From the response headers: `X-Request-ID: req-7c1a4e2b-8812-4d1a-bf92-182390a4215e`
   - Or locate the request in `/observability` under the **Operational Request Trace Ring Buffer**.

2. **Inspect Trace Stages via REST**:
   ```bash
   curl -X GET "http://localhost:8000/api/v1/observability/traces/req-7c1a4e2b-8812-4d1a-bf92-182390a4215e"
   ```
   *Example response breakdown*:
   ```json
   {
     "request_id": "req-7c1a4e2b-8812-4d1a-bf92-182390a4215e",
     "duration_ms": 1420.5,
     "stage_latencies": {
       "retrieval": 32.4,
       "reranking": 58.1,
       "context_assembly": 4.2,
       "generation": 1245.8,
       "verification": 80.0
     }
   }
   ```
   **Diagnosis**: Retrieval (32.4ms) and Reranking (58.1ms) were rapid. The bottleneck was `generation` (1245.8ms), indicating LLM inference latency on Ollama or high token generation count.

3. **Grep Correlated Logs**:
   ```bash
   grep "req-7c1a4e2b-8812-4d1a-bf92-182390a4215e" logs/app.log
   ```
   All log lines across middleware, retrieval, reranker, generation, and verification will appear chronologically correlated.

4. **Diagnosing Zero-Result Queries**:
   - If `rag_retrieval_zero_results_total` increases, inspect traces with `candidate_count: 0`.
   - Verify whether the user's vocabulary matches indexed content or if the lexical tsquery was overly constrained.

5. **Diagnosing Rate Limit Violations**:
   - Check `rag_rate_limit_exceeded_total` and traces returning HTTP 429.
   - Inspect client IP in logs to determine whether a client requires dedicated API key provisioning.

---

## 12. Production Operations, Alerting Rules, & Capacity Planning

Recommended Prometheus alert rules (`infrastructure/monitoring/prometheus/alert.rules`):

```yaml
groups:
  - name: enterprise_rag_alerts
    rules:
      - alert: HighErrorRate
        expr: (sum(rate(rag_requests_total{status=~"5.."}[5m])) / sum(rate(rag_requests_total[5m]))) * 100 > 5
        for: 2m
        labels:
          severity: critical
        annotations:
          summary: "High API error rate (> 5%) on Enterprise RAG Assistant"

      - alert: HighRequestLatencyP95
        expr: histogram_quantile(0.95, sum(rate(rag_request_duration_seconds_bucket[5m])) by (le)) > 3.0
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "P95 request latency exceeds 3.0 seconds"

      - alert: DatabaseDisconnected
        expr: rag_database_connected == 0
        for: 30s
        labels:
          severity: critical
        annotations:
          summary: "PostgreSQL database connection lost"

      - alert: HighZeroResultRate
        expr: (sum(rate(rag_retrieval_zero_results_total[5m])) / sum(rate(rag_retrieval_requests_total[5m]))) * 100 > 20
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Over 20% of retrieval queries returning zero results"
```

