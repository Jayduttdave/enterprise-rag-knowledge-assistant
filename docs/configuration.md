# Configuration & Environment Variables Reference
## Enterprise RAG Knowledge Assistant

---

## 1. Overview

The **Enterprise RAG Knowledge Assistant** uses Pydantic Settings (`pydantic-settings`) to manage configuration via typed environment variables. Default values are tailored for local developer velocity, while production environments override them using environment variables or container secrets.

Configuration can be supplied via a `.env` file in the project root or through standard environment variables.

---

## 2. Configuration Groups

### 2.1 Application & Environment

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `ENVIRONMENT` | `string` | `development` | Deployment mode: `development`, `staging`, `production`, `test`. Set to `production` in live environments. |
| `DEBUG` | `boolean` | `false` | Enables verbose stack traces in development. Must be `false` in production. |
| `APP_NAME` | `string` | `Enterprise RAG Knowledge Assistant` | Application service title. |
| `APP_VERSION` | `string` | `0.1.0` | Semantic application release version. |
| `API_V1_PREFIX` | `string` | `/api/v1` | URL prefix for REST API version 1. |
| `HOST` | `string` | `0.0.0.0` | Network interface to bind Uvicorn server. |
| `PORT` | `integer` | `8000` | Port on which the FastAPI ASGI server listens. |
| `LOG_LEVEL` | `string` | `INFO` | Minimum log severity: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. Set `INFO` in production. |
| `LOG_FORMAT` | `string` | `json` | Output formatting: `json` (production structured logs) or `console` (human-readable colored logs). |

---

### 2.2 Database & Connection Pooling (PostgreSQL 16 + pgvector)

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `DATABASE_URL` | `string` | `postgresql+asyncpg://...` | **Required in production**. Async connection URI used by SQLAlchemy for application traffic. Must use SSL in production (`?ssl=require`). |
| `DATABASE_SYNC_URL` | `string` | `postgresql+psycopg://...` | **Required in production**. Synchronous connection URI used by Alembic for running database migrations. |
| `DATABASE_POOL_SIZE` | `integer` | `10` | Base number of concurrent database connections maintained in the pool per worker. Set to `20` in production. |
| `DATABASE_MAX_OVERFLOW` | `integer` | `20` | Max temporary connections allowed beyond pool size during high-traffic spikes. |
| `DATABASE_POOL_TIMEOUT` | `integer` | `30` | Seconds to wait before timing out on acquiring a database connection from the pool. |
| `DATABASE_POOL_RECYCLE` | `integer` | `1800` | Seconds after which connections are recycled (30 minutes default) to prevent stale connections. |

---

### 2.3 Embeddings & Vector Search (Phase 3 & Phase 4)

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `EMBEDDING_PROVIDER` | `string` | `sentence-transformers` | Embedding engine: `sentence-transformers` or `mock`. |
| `EMBEDDING_MODEL` | `string` | `all-MiniLM-L6-v2` | Hugging Face model identifier for dense representations. |
| `EMBEDDING_DIMENSION` | `integer` | `384` | Dimensionality of generated vector embeddings. Must match database vector column size. |
| `EMBEDDING_BATCH_SIZE` | `integer` | `32` | Batch size for generating embeddings during document ingestion. |
| `RETRIEVAL_TOP_K` | `integer` | `5` | Default number of top dense candidates to retrieve in standalone vector search. |
| `RETRIEVAL_MIN_SIMILARITY`| `float` | `None` | Optional cosine similarity threshold in $[-1.0, 1.0]$. Chunks below threshold are omitted. |

---

### 2.4 Hybrid Retrieval & Reciprocal Rank Fusion (Phase 6)

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `HYBRID_CANDIDATE_K` | `integer` | `20` | Depth of candidate pool retrieved per sub-retriever (vector & lexical) before fusion. |
| `RRF_K` | `integer` | `60` | Reciprocal Rank Fusion smoothing constant ($k$ in $1/(k + \text{rank})$). Standard is `60`. |

---

### 2.5 Cross-Encoder Precision Reranking (Phase 7)

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `RERANKER_ENABLED` | `boolean` | `true` | Enables two-stage precision reranking on top of hybrid retrieval. |
| `RERANKER_PROVIDER` | `string` | `cross-encoder` | Reranker engine: `cross-encoder` or `mock`. |
| `RERANKER_MODEL` | `string` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Hugging Face model identifier for cross-encoder transformer. |
| `RERANKER_TOP_K` | `integer` | `5` | Number of final top-ranked candidates retained after cross-attention scoring. |
| `RERANKER_CANDIDATE_K` | `integer` | `20` | Number of initial hybrid candidates evaluated by the cross-encoder. |
| `RERANKER_BATCH_SIZE` | `integer` | `16` | Batch size for cross-encoder pair evaluation in thread pool. |
| `RERANKER_MAX_LENGTH` | `integer` | `512` | Maximum token sequence length for concatenated `(query, chunk)` pair. |
| `RERANKER_DEVICE` | `string` | `cpu` | Device allocation: `cpu` or `cuda`. Designed for low-cost CPU execution. |

---

### 2.6 Grounded LLM Generation (Phase 8)

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `LLM_ENABLED` | `boolean` | `true` | Enables generative question-answering capabilities. |
| `LLM_PROVIDER` | `string` | `ollama` | Backend provider: `ollama`, `openai`, `azure`, or `mock`. |
| `LLM_MODEL` | `string` | `llama3:8b` | Model name (e.g. `llama3:8b`, `gpt-4o-mini`, `gpt-4-turbo`). |
| `LLM_TEMPERATURE` | `float` | `0.0` | Sampling temperature. Kept at `0.0` for deterministic, grounded factual QA. |
| `LLM_MAX_TOKENS` | `integer` | `1024` | Maximum tokens permitted in generated response completion. |
| `LLM_TIMEOUT_SECONDS` | `float` | `60.0` | Upstream timeout for LLM provider response generation. |
| `LLM_MAX_CONTEXT_CHUNKS`| `integer` | `5` | Maximum number of reranked evidence chunks included in context prompt. |
| `LLM_MAX_CONTEXT_TOKENS`| `integer` | `4000` | Token budget ceiling for assembled context text. |
| `OLLAMA_BASE_URL` | `string` | `http://localhost:11434` | Endpoint URL for local/self-hosted Ollama daemon. |
| `OPENAI_API_KEY` | `string` | `""` | Required if `LLM_PROVIDER=openai`. Injected securely via secrets manager. |
| `OPENAI_API_BASE` | `string` | `https://api.openai.com/v1` | Base API endpoint for OpenAI or compatible proxy. |

---

### 2.7 Citation & Evidence Verification (Phase 9)

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `VERIFICATION_ENABLED` | `boolean` | `true` | Enables independent claim extraction and citation verification. |
| `VERIFICATION_MAX_CLAIMS`| `integer` | `10` | Maximum number of atomic claims extracted per answer for verification. |
| `VERIFICATION_MAX_EVIDENCE_PER_CLAIM` | `integer` | `5` | Maximum evidence excerpts analyzed per propositional claim. |
| `VERIFICATION_MAX_EXCERPT_LENGTH` | `integer` | `500` | Maximum character length for extracted supporting evidence spans. |
| `VERIFICATION_TIMEOUT_SECONDS` | `float` | `30.0` | Timeout for evidence verification pipeline execution. |

---

### 2.8 Security, Authentication & Rate Limiting (Phase 11 & Phase 16)

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `AUTH_ENABLED` | `boolean` | `false` | When `true`, requests require API Key authentication. Set `true` in production. |
| `API_KEYS` | `list[str]` | `[]` | JSON or comma-separated list of valid authorized API keys. |
| `API_KEY_HEADER` | `string` | `X-API-Key` | Header name inspected for API key (also accepts `Authorization: Bearer`). |
| `CORS_ORIGINS` | `list[str]` | `["http://localhost:3000"]` | Allowed CORS origins. In production, specify exact domain (NO wildcards `*`). |
| `MAX_JSON_PAYLOAD_BYTES` | `integer` | `2097152` | 2 MB ceiling on incoming JSON request bodies (413 Payload Too Large). |
| `MAX_UPLOAD_SIZE_MB` | `integer` | `25` | Maximum permitted file upload size for document ingestion. |
| `SECURITY_HEADERS_ENABLED` | `boolean` | `true` | Injects `X-Content-Type-Options`, `X-Frame-Options`, `X-XSS-Protection`, CSP. |
| `RATE_LIMIT_ENABLED` | `boolean` | `true` | Enables sliding-window rate limiting. |
| `RATE_LIMIT_DEFAULT_REQUESTS` | `integer` | `100` | Max requests per window for standard endpoints (e.g. search, documents). |
| `RATE_LIMIT_DEFAULT_WINDOW_SECONDS` | `integer` | `60` | Window duration in seconds for default rate limit tier. |
| `RATE_LIMIT_EXPENSIVE_REQUESTS` | `integer` | `20` | Max requests per window for expensive endpoints (`/ask`, `/search/reranked`). |
| `RATE_LIMIT_EXPENSIVE_WINDOW_SECONDS` | `integer` | `60` | Window duration in seconds for expensive rate limit tier. |

---

### 2.9 Observability & Telemetry (Phase 14)

| Variable | Type | Default | Description & Safe Production Usage |
| :--- | :---: | :---: | :--- |
| `METRICS_ENABLED` | `boolean` | `true` | Enables Prometheus metric exposition at `/metrics`. |
| `TRACING_ENABLED` | `boolean` | `true` | Enables in-memory request latency and stage tracing. |
| `TELEMETRY_BUFFER_SIZE`| `integer` | `100` | Capacity of the in-memory circular trace buffer. |
| `OTEL_ENABLED` | `boolean` | `false` | Enables external OpenTelemetry exporter if configured. |

---

## 3. Production Environment Template (`.env.production.example`)

```ini
ENVIRONMENT=production
DEBUG=false
APP_NAME="Enterprise RAG Knowledge Assistant"
APP_VERSION="0.1.0"
HOST=0.0.0.0
PORT=8000
LOG_LEVEL=INFO
LOG_FORMAT=json

# Network & CORS
CORS_ORIGINS=["https://rag.enterprise.internal"]
MAX_JSON_PAYLOAD_BYTES=2097152
SECURITY_HEADERS_ENABLED=true

# Authentication & Rate Limiting
AUTH_ENABLED=true
API_KEYS=["prod-sec-key-alpha-99824", "prod-sec-key-beta-11492"]
RATE_LIMIT_ENABLED=true
RATE_LIMIT_DEFAULT_REQUESTS=100
RATE_LIMIT_EXPENSIVE_REQUESTS=20

# Database
DATABASE_URL=postgresql+asyncpg://rag_app_user:PROD_PASSWORD@postgres.internal:5432/rag_production?ssl=require
DATABASE_SYNC_URL=postgresql+psycopg://rag_app_user:PROD_PASSWORD@postgres.internal:5432/rag_production?ssl=require
DATABASE_POOL_SIZE=20

# Models & Generation
EMBEDDING_PROVIDER=sentence-transformers
EMBEDDING_MODEL=all-MiniLM-L6-v2
RERANKER_ENABLED=true
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=sk-proj-YOUR_ACTUAL_SECRET_KEY
```
