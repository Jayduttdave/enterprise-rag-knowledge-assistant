# Enterprise RAG Knowledge Assistant — Production Cloud Deployment Guide

This document defines the deployment architecture, configuration, infrastructure requirements, verification steps, and operational runbook for deploying the **Enterprise RAG Knowledge Assistant** into live production.

---

## 1. Production Architecture Overview

The system is deployed using a decoupled, container-native micro-architecture designed for reliability, reproducibility, and minimal operational complexity.

```text
                                  INTERNET
                                     │
                     ┌───────────────┴───────────────┐
                     ▼                               ▼
       https://rag.yourdomain.com       https://api.yourdomain.com
            (or *.vercel.app)             (or *.onrender.com)
                     │                               │
                     │ (HTTPS / TLS 1.3)             │ (HTTPS / TLS 1.3)
                     ▼                               ▼
        ┌─────────────────────────┐     ┌─────────────────────────┐
        │   Production Frontend   │────▶│    FastAPI Backend      │
        │   (Next.js 14 App Rtr)  │     │   (Python 3.12 / ASGI)  │
        └─────────────────────────┘     └────────────┬────────────┘
                                                     │
                             ┌───────────────────────┼───────────────────────┐
                             ▼                       ▼                       ▼
                ┌─────────────────────────┐ ┌─────────────────┐ ┌─────────────────┐
                │  PostgreSQL 16+pgvector │ │  LLM Provider   │ │   Prometheus    │
                │  - HNSW Index (384-d)   │ │  (Ollama/OpenAI/│ │    Scraper      │
                │  - GIN Index (tsvector) │ │   Azure OpenAI) │ │   (Port 9090)   │
                │  - Managed Cloud DB     │ └─────────────────┘ └─────────────────┘
                └─────────────────────────┘
```

### Key Architectural Characteristics:
- **Stateless Application Tier**: The FastAPI backend stores zero state on ephemeral local disks. Uploaded files are parsed and chunked in-memory, with text chunks, 384-dimensional embeddings, and tsvectors persisted directly to PostgreSQL.
- **Single Source of Truth**: PostgreSQL 16 with `pgvector` serves as the unified transactional database, dense vector index, and sparse lexical inverted index.
- **Hardware Acceleration Optional**: The embedding model (`sentence-transformers/all-MiniLM-L6-v2`) and cross-encoder reranker (`cross-encoder/ms-marco-MiniLM-L-6-v2`) run efficiently on multi-core CPUs without requiring dedicated GPUs.
- **Security-First Boundary**: OWASP security headers, payload size bounding (2 MB), sliding-window rate limiting, and safe log redaction (zero vector leakage) protect production workloads.

---

## 2. Infrastructure Provider Recommendations

The architecture is portable across cloud providers. Recommended managed services based on cost, compatibility, and simplicity:

| Component | Recommended Provider | Alternative Providers | Rationale |
| :--- | :--- | :--- | :--- |
| **Frontend** | **Vercel** | Railway, Render, Netlify, Cloudflare Pages | Native Next.js App Router support, edge routing, automated CI/CD from Git. |
| **Backend API** | **Render** or **Railway** | Fly.io, AWS ECS / App Runner, GCP Cloud Run | Dockerfile support, automatic HTTPS, health probe integration, environment secret management. |
| **Database** | **Supabase** or **Neon** | Railway Postgres, AWS RDS for PostgreSQL, Aiven | Native PostgreSQL 16 with built-in `pgvector` extension and SSL connection pooling. |
| **LLM Provider** | **OpenAI / Azure OpenAI** | Self-hosted Ollama (GPU VM), Groq, Together AI | High availability, zero local GPU management overhead, strict JSON schema support. |
| **Observability** | **In-App / Prometheus** | Grafana Cloud, Datadog | Native `/metrics` endpoint (Prometheus format) + live in-app dashboard (`/observability`). |

---

## 3. Environment Variables Specification

All configuration is managed via environment variables. In production, set these variables securely in your cloud hosting provider's dashboard:

### Application & Network
```ini
ENVIRONMENT=production
DEBUG=false
APP_NAME="Enterprise RAG Knowledge Assistant"
APP_VERSION="0.1.0"
HOST=0.0.0.0
PORT=8000
WORKERS=2
LOG_LEVEL=INFO
LOG_FORMAT=json
```

### CORS & Security
```ini
# Explicit comma-separated or JSON list of production frontend origins (NO WILDCARDS in production)
CORS_ORIGINS=["https://rag.yourdomain.com","https://enterprise-rag.vercel.app"]
MAX_JSON_PAYLOAD_BYTES=2097152
SECURITY_HEADERS_ENABLED=true
RATE_LIMIT_ENABLED=true
RATE_LIMIT_DEFAULT_REQUESTS=100
RATE_LIMIT_DEFAULT_WINDOW_SECONDS=60
RATE_LIMIT_EXPENSIVE_REQUESTS=20
RATE_LIMIT_EXPENSIVE_WINDOW_SECONDS=60

# Optional API Authentication (if enabled, requests require X-API-Key header)
AUTH_ENABLED=false
API_KEYS=[]
API_KEY_HEADER=X-API-Key
```

### PostgreSQL + pgvector Database
```ini
# Async connection string for SQLAlchemy application traffic
DATABASE_URL=postgresql+asyncpg://<user>:<password>@<host>:<port>/<dbname>?ssl=require

# Sync connection string for Alembic database schema migrations
DATABASE_SYNC_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<dbname>?ssl=require

DATABASE_POOL_SIZE=10
DATABASE_MAX_OVERFLOW=20
DATABASE_POOL_TIMEOUT=30
DATABASE_POOL_RECYCLE=1800
```

### Embeddings & Cross-Encoder Reranker
```ini
EMBEDDING_PROVIDER=sentence-transformers
EMBEDDING_MODEL=all-MiniLM-L6-v2
EMBEDDING_DIMENSION=384
EMBEDDING_BATCH_SIZE=32

RERANKER_ENABLED=true
RERANKER_PROVIDER=cross-encoder
RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2
RERANKER_TOP_K=5
RERANKER_CANDIDATE_K=20
RERANKER_BATCH_SIZE=16
RERANKER_MAX_LENGTH=512
RERANKER_DEVICE=cpu
```

### LLM Provider Configuration
```ini
LLM_ENABLED=true
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_TEMPERATURE=0.0
LLM_MAX_TOKENS=1024
LLM_TIMEOUT_SECONDS=60.0

# If using OpenAI:
OPENAI_API_KEY=sk-proj-...
OPENAI_API_BASE=https://api.openai.com/v1

# If using Azure OpenAI:
# LLM_PROVIDER=azure
# AZURE_OPENAI_API_KEY=...
# AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
# AZURE_OPENAI_DEPLOYMENT_NAME=gpt-4o-mini
# AZURE_OPENAI_API_VERSION=2024-02-15-preview

# If using Self-Hosted Ollama:
# LLM_PROVIDER=ollama
# LLM_MODEL=llama3:8b
# OLLAMA_BASE_URL=http://your-ollama-host:11434
```

### Observability & Tracing
```ini
METRICS_ENABLED=true
TELEMETRY_BUFFER_SIZE=100
TRACING_ENABLED=true
```

### Frontend Environment Variables (Vercel)
```ini
# Public URL of the backend API (without trailing slash)
NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1
```

---

## 4. Production Database Setup (PostgreSQL + pgvector)

### Step 4.1: Provision Database
Create a PostgreSQL 16 database on **Supabase**, **Neon**, or **Railway**.

### Step 4.2: Enable `vector` Extension
In your database SQL editor, verify or execute:
```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

### Step 4.3: Execute Migrations
Run Alembic migrations against your production database connection string:
```bash
DATABASE_SYNC_URL="postgresql+psycopg://user:password@host:port/dbname?ssl=require" alembic upgrade head
```

### Step 4.4: Verify Production Compatibility
Run the automated verification script:
```bash
DATABASE_URL="postgresql+asyncpg://user:password@host:port/dbname?ssl=require" python scripts/verify_production_db.py
```
Expected output:
```text
[OK] PostgreSQL reachable in 18.2ms
[OK] pgvector extension installed: version 0.7.0
[OK] All 5 required application tables present
[OK] HNSW vector index 'ix_chunks_embedding_hnsw' verified
[OK] GIN tsvector index 'ix_chunks_tsv_content' verified
[OK] Vector cosine distance operator verified
=== Production Database Compatibility Verification: PASSED ===
```

---

## 5. Backend API Deployment

### Option A: Deploy to Render / Railway (Docker)
1. Fork or push repository to GitHub.
2. In **Render** or **Railway**, create a new **Web Service** pointing to the repository.
3. Configure build type: **Docker** (`Dockerfile`).
4. Set environment variables (Section 3).
5. Configure health check path: `/health`.
6. Deploy service. The multi-stage `Dockerfile` will automatically build the slim runtime container and start the ASGI server via `entrypoint.sh`.

### Option B: Deploy with Docker Compose on Ubuntu VM
```bash
# Clone repository
git clone https://github.com/your-org/enterprise-rag-assistant.git
cd enterprise-rag-assistant

# Copy and populate production environment
cp .env.example .env.prod
# Edit .env.prod with production secrets

# Launch multi-container stack
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build

# Verify running containers
docker compose -f docker-compose.prod.yml ps
```

---

## 6. Frontend Deployment (Vercel)

1. Import repository in **Vercel**.
2. Set **Root Directory**: `frontend`.
3. Set **Framework Preset**: `Next.js`.
4. Configure Environment Variables:
   - `NEXT_PUBLIC_API_URL`: `https://api.yourdomain.com/api/v1` (or your Render/Railway backend URL).
5. Click **Deploy**.
6. Note the public URL (e.g., `https://enterprise-rag.vercel.app`).
7. Update `CORS_ORIGINS` in your backend environment variables to include the Vercel URL.

---

## 7. Seed Production Enterprise Corpus

To populate the database with the verified **Northstar Technologies** fictional enterprise demo corpus:

```bash
DATABASE_URL="postgresql+asyncpg://user:password@host:port/dbname?ssl=require" python scripts/seed_production_corpus.py
```

This ingests 5 realistic documents:
- `Northstar_Company_Overview_2026.txt`
- `Northstar_Information_Security_Standard_2026.txt`
- `Northstar_Legacy_Remote_Policy_2025.txt` (for temporal contradiction testing)
- `Northstar_Data_Retention_Policy_v3.txt`
- `Northstar_Infrastructure_Architecture.txt`

---

## 8. Verification & Production Smoke Testing

Run the automated production smoke test suite against your live deployed services:

```bash
python scripts/production_smoke_test.py \
  --api-url "https://api.yourdomain.com" \
  --frontend-url "https://rag.yourdomain.com"
```

The script exercises:
- Infrastructure probes (`/health`, `/ready`, `/live`, `/ping`)
- Observability exposition (`/metrics`, `/api/v1/observability/telemetry`)
- All 4 retrieval strategies (`vector`, `lexical`, `hybrid`, `reranked`)
- End-to-end grounded RAG (`POST /api/v1/ask`)
- Claim verification & citation audit (`POST /api/v1/ask/verified`)
- Security guardrails & RFC 7807 error format
- Frontend landing page, Assistant, Knowledge Base, Search Lab, Evidence, Evaluation, and Observability pages.

---

## 9. Model Cold Start & Latency Profile

In a containerized environment without persistent memory caching, first-request cold-start latencies reflect model weights loading:

| Component | First Invocations (Cold) | Subsequent Invocations (Warm) | Notes |
| :--- | :--- | :--- | :--- |
| **Embedding Engine** (`all-MiniLM-L6-v2`) | ~1,200 ms | ~18 - 25 ms | Loaded once per worker process into RAM. |
| **Cross-Encoder Reranker** (`ms-marco-MiniLM`) | ~1,500 ms | ~35 - 50 ms | Loaded once per worker process. |
| **PostgreSQL HNSW Vector Search** | ~10 ms | ~2 - 4 ms | In-memory HNSW index graph traversal. |
| **PostgreSQL Full-Text Search (GIN)** | ~6 ms | ~1 - 2 ms | Native GIN inverted index lookup. |
| **LLM Generation** (Cloud API) | ~400 ms | ~250 - 600 ms | Network roundtrip + token streaming time. |
| **Evidence Verification** | ~45 ms | ~25 - 40 ms | In-memory NLI inference / citation parsing. |

---

## 10. Rollback & Disaster Recovery Runbook

### Reverting an Application Deployment
1. **Frontend (Vercel)**:
   - Navigate to **Deployments** tab.
   - Locate the previous successful build.
   - Click **Instant Rollback**.
2. **Backend (Render / Railway)**:
   - Navigate to the deployment timeline.
   - Select the previous stable commit and click **Rollback**.

### Database Schema Rollback
To downgrade the latest database migration:
```bash
DATABASE_SYNC_URL="postgresql+psycopg://..." alembic downgrade -1
```

### Database Recovery (RPO / RTO)
- **RPO (Recovery Point Objective)**: 5 minutes using continuous WAL archiving on Supabase/Neon.
- **RTO (Recovery Time Objective)**: 15 minutes using automated snapshot restoration.

---

## 11. Troubleshooting Common Production Failures

### 1. `Connection failure: 504 Gateway Timeout` or slow startup
- **Cause**: Backend container running low on memory during model initialization.
- **Fix**: Allocate at least 1 GB RAM (ideally 2 GB) to backend container instances.

### 2. `CORS Policy Blocked` in browser DevTools
- **Cause**: Frontend origin not listed in backend `CORS_ORIGINS`.
- **Fix**: Update backend environment variable `CORS_ORIGINS` with exact frontend origin including `https://` (e.g. `["https://enterprise-rag.vercel.app"]`).

### 3. `function cosine_distance does not exist` or `type vector does not exist`
- **Cause**: `pgvector` extension not enabled on target database.
- **Fix**: Execute `CREATE EXTENSION IF NOT EXISTS vector;` in PostgreSQL SQL editor.

### 4. `LLM provider unreachable`
- **Cause**: Missing or invalid `OPENAI_API_KEY` or offline Ollama URL.
- **Fix**: Verify API key credentials or set `LLM_PROVIDER=mock` for testing. The system gracefully returns an informative grounded refusal rather than crashing.

---

## 12. Infrastructure Cost Awareness

- **Frontend (Vercel)**: Free tier (Hobby) or $20/month (Pro).
- **Backend (Render / Railway)**: ~$7 - $15/month for 1 GB - 2 GB RAM standard container instance.
- **Database (Supabase / Neon)**: Free tier (up to 500 MB storage with pgvector) or $25/month for dedicated production instance.
- **LLM API (OpenAI / Azure)**: Pay-as-you-go (~$0.15 per 1M tokens with `gpt-4o-mini`).
- **Total Estimated Operating Cost**: $0 to ~$30/month for a production portfolio deployment.

