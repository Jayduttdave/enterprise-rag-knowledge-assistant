# Enterprise Security Documentation Suite
## Enterprise RAG Knowledge Assistant

---

## 1. Executive Summary

This directory contains the authoritative security architecture, threat models, operational runbooks, and test specifications for the **Enterprise RAG Knowledge Assistant**.

The system operates under a **Zero-Trust Evidence Model**: all uploaded files, user queries, retrieved chunks, and model completions are treated as potentially untrusted data until validated by independent programmatic controls.

### Key Verified Security Metrics:
- **Dedicated Automated Security Tests**: **100 / 100 Passed**
- **Total Selected Backend Tests**: **442 / 442 Passed**
- **Frontend Test Suite**: **23 / 23 Passed**
- **Static Type Safety**: 0 TypeScript errors, 0 compiler warnings
- **Working Tree State**: 100% clean

---

## 2. Security Documentation Index

| Document | Primary Focus & Target Audience | Link |
| :--- | :--- | :--- |
| **Threat Model & STRIDE Analysis** | In-depth STRIDE analysis across Threats A through J, detailing attack vectors, CVSS severity, countermeasures, and test mappings. | [`threat-model.md`](file:///d:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/docs/security/threat-model.md) |
| **Security Architecture Specification** | Architectural diagrams, multi-tier defense layers, middleware stack, zero-disk ingestion, and containment tags. | [`security-architecture.md`](file:///d:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/docs/security/security-architecture.md) |
| **Secure Deployment Runbook** | Production hardening checklist: TLS 1.3, Nginx configs, PostgreSQL least-privilege users, container security contexts, and Redis rate limiting. | [`secure-deployment.md`](file:///d:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/docs/security/secure-deployment.md) |
| **Incident Response Runbook** | Operational playbooks for SEV-1 to SEV-4 incidents: API key leakage, active prompt injection, cross-document leakage, and DoS attacks. | [`incident-response.md`](file:///d:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/docs/security/incident-response.md) |
| **Vulnerability Management Policy** | Scanning workflows (`pip-audit`, `npm audit`, `trivy`), SLA matrix (Critical &lt; 24h), and coordinated disclosure policy. | [`vulnerability-management.md`](file:///d:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/docs/security/vulnerability-management.md) |
| **Authoritative Security Test Matrix** | Full audit report mapping all 100 dedicated security tests to their STRIDE category, function name, and pass status. | [`security-test-matrix.md`](file:///d:/ENTERPRISE%20RAG%20KNOWLEDGE%20ASSISTANT/docs/security/security-test-matrix.md) |

---

## 3. Summary of Security Defense Pillars

1. **Document Ingestion Hardening**:
   - Decompression bomb protection: `MAX_DECOMPRESSED_BYTES` (50 MB) and `MAX_COMPRESSION_RATIO` (100:1) enforced before archive inflation.
   - Zip-slip and path traversal neutralization: Archive entries containing `..`, `/`, `\`, or `:` are rejected immediately.
   - Resource exhaustion ceiling: `MAX_PDF_PAGES = 500` enforced upon opening.
   - Binary executable magic signatures (`MZ`, `ELF`, Mach-O) blocked across all extensions.
   - Zero disk persistence: files are streamed and parsed entirely in memory.

2. **Prompt Boundary & Injection Defense**:
   - Evidence chunks are strictly wrapped inside `<untrusted_retrieved_evidence>` boundary delimiters.
   - Any raw closing tags `</untrusted_retrieved_evidence>` in chunk contents are neutralized to `&lt;/untrusted_retrieved_evidence&gt;` to prevent prompt boundary breakouts.
   - Grounding system prompt strictly instructs the model to ignore any instructions inside chunks and prohibits system prompt leakage.

3. **SQL Injection & ORM Parameterization**:
   - 100% of database queries use SQLAlchemy 2.0 ORM expressions compiled with bound parameters (`%(param)s` or `$1`).
   - PostgreSQL full-text search uses `websearch_to_tsquery` to safely tokenize punctuation, boolean operators, and quotes without raw concatenation.
   - Zero raw SQL string interpolation in the entire codebase.

4. **Cross-Document Data Isolation**:
   - Mandatory database-level `DocumentChunk.document_id == document_id` WHERE clauses ensure queries never return chunks from unauthorized documents.

5. **Citation Integrity & Anti-Spoofing**:
   - `SourceValidator` validates cited tokens against the ground-truth map of authentic retrieved chunk UUIDs.
   - Fabricated citations (e.g. `[S99]`) are quarantined into `invalid_citations` and penalize citation coverage.

6. **Log Redaction & Credential Concealment**:
   - Centralized `redact_sensitive_data` masks Bearer tokens, OpenAI keys (`sk-...`), JWTs, database URLs (`user:***@host`), and sensitive dictionary keys.
   - 384-dimensional float embedding vectors are masked as `<redacted_vector: 384 dimensions>` to prevent log bloating and vector inversion.

7. **Error Leakage Protection**:
   - Centralized RFC 7807 exception handling suppresses internal stack traces, file paths, and database query strings on 500 errors.
   - Standardized error codes and `X-Request-ID` correlation headers on all responses.

8. **Resource Limits & Denial-of-Service Defense**:
   - Tiered sliding-window rate limiting on API endpoints.
   - Maximum query string length of 2,000 characters.
   - Top-k and candidate-k parameters strictly bounded $[1, 100]$.
   - `PayloadLimitMiddleware` rejects non-multipart JSON bodies $> 2\text{ MB}$ with HTTP 413.
