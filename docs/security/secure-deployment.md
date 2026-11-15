# Secure Deployment & Production Hardening Runbook
## Enterprise RAG Knowledge Assistant

---

## 1. Overview

This runbook outlines mandatory hardening controls, infrastructure configurations, and operational practices required to deploy the **Enterprise RAG Knowledge Assistant** into live production environments.

---

## 2. Network Isolation & Reverse Proxy Configuration

### 2.1 TLS 1.3 & Edge Termination
- **Mandatory TLS**: The FastAPI application must never be exposed directly to the public internet on raw HTTP. All external traffic must terminate at a reverse proxy (e.g., Nginx, Traefik, AWS ALB, Cloudflare).
- **Minimum Protocol**: TLS 1.2 or TLS 1.3 with modern cipher suites:
  ```text
  TLS_AES_256_GCM_SHA384
  TLS_CHACHA20_POLY1305_SHA256
  ECDHE-ECDSA-AES256-GCM-SHA384
  ```
- **HSTS Enforcement**: Enable HTTP Strict Transport Security:
  ```nginx
  add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload" always;
  ```

### 2.2 Reverse Proxy Configuration Example (Nginx)
```nginx
server {
    listen 443 ssl http2;
    server_name rag.enterprise.internal;

    ssl_certificate /etc/ssl/certs/rag-assistant.crt;
    ssl_certificate_key /etc/ssl/private/rag-assistant.key;
    ssl_protocols TLSv1.2 TLSv1.3;

    # Payload ceiling enforcement at edge
    client_max_body_size 25M;

    # Security headers
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self';" always;

    location / {
        proxy_pass http://rag-backend:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-ID $request_id;
        proxy_read_timeout 60s;
    }
}
```

---

## 3. Database Hardening (PostgreSQL 16 + pgvector)

### 3.1 Least-Privilege Role Separation
In production, do NOT run the application under the `postgres` superuser role. Create dedicated application and migration roles:

```sql
-- 1. Create limited application user
CREATE USER rag_app_user WITH PASSWORD 'STRONG_RANDOMLY_GENERATED_PASSWORD';

-- 2. Grant table permissions only
GRANT CONNECT ON DATABASE rag_production TO rag_app_user;
GRANT USAGE ON SCHEMA public TO rag_app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO rag_app_user;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO rag_app_user;

-- 3. Prevent DDL execution by application user in production
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM rag_app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO rag_app_user;
```

### 3.2 SSL Connection Enforcement
Configure the backend `DATABASE_URL` with SSL verification:
```bash
DATABASE_URL=postgresql+asyncpg://rag_app_user:PASSWORD@postgres.internal:5432/rag_production?ssl=require
```

### 3.3 Connection Pool & Resource Guardrails
In `app/core/config.py`:
- `DATABASE_POOL_SIZE`: Set to 20 per container instance.
- `DATABASE_MAX_OVERFLOW`: Set to 10.
- `DATABASE_TIMEOUT`: Set to 30 seconds.

---

## 4. Container & Pod Hardening

### 4.1 Non-Root User Execution
The Dockerfile must enforce a dedicated non-root user:
```dockerfile
# Create unprivileged application user
RUN groupadd -g 10001 raggroup && \
    useradd -u 10001 -g raggroup -s /sbin/nologin -M raguser

USER 10001:10001
```

### 4.2 Read-Only Root Filesystem & Capabilities
In Kubernetes / Docker Compose:
```yaml
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  readOnlyRootFilesystem: true
  allowPrivilegeEscalation: false
  capabilities:
    drop:
      - ALL
```
Provide an ephemeral tmpfs volume for `/tmp` if required:
```yaml
volumeMounts:
  - mountPath: /tmp
    name: ephemeral-tmp
volumes:
  - name: ephemeral-tmp
    emptyDir:
      medium: Memory
      sizeLimit: 64Mi
```

---

## 5. Secret Management & Credential Injection

1. **Zero Hardcoded Secrets**: No API keys, database passwords, or JWT secrets may reside in code repositories, Docker images, or `.env` files checked into git.
2. **Environment Variable Injection**:
   Inject secrets at runtime via enterprise secret stores:
   - AWS Secrets Manager / Parameter Store
   - HashiCorp Vault
   - Kubernetes Secrets (sealed or CSI driver)
3. **Mandatory Production Variables**:
   - `ENVIRONMENT=production`
   - `DEBUG=false`
   - `AUTH_ENABLED=true`
   - `API_KEYS=["secret_key_1", "secret_key_2"]`
   - `DATABASE_URL=postgresql+asyncpg://...`
   - `OPENAI_API_KEY=sk-...` (if using OpenAI provider)

---

## 6. Multi-Instance Rate Limiting Migration (Redis)

The default `InMemoryRateLimiter` operates in process-local memory. In multi-replica Kubernetes clusters, replace the in-memory backend with a Redis-backed token bucket to ensure global request counting:

```python
# Production Multi-Instance Redis Adapter (Pattern)
import redis.asyncio as aioredis
from app.core.rate_limit import BaseRateLimiter

class RedisRateLimiter(BaseRateLimiter):
    def __init__(self, redis_url: str):
        self._redis = aioredis.from_url(redis_url, decode_responses=True)

    async def is_rate_limited(self, key: str, max_requests: int, window_seconds: int):
        current_window = int(time.time() // window_seconds)
        redis_key = f"ratelimit:{key}:{current_window}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(redis_key)
            pipe.expire(redis_key, window_seconds + 1)
            count, _ = await pipe.execute()
        
        if count > max_requests:
            return True, 0, window_seconds
        return False, max_requests - count, 0
```

---

## 7. Health Probe & Monitoring Security

1. **Liveness & Readiness Isolation**:
   - `/api/v1/health/live`: Lightweight process-liveness probe (HTTP 200).
   - `/api/v1/health/ready`: Deep dependency check (PostgreSQL connectivity + pgvector extension status).
2. **Restricting Internal Endpoints**:
   - Ensure `/metrics` (Prometheus) is not accessible from the public internet. Restrict `/metrics` to the internal VPC or Kubernetes cluster subnet via reverse proxy rules.

