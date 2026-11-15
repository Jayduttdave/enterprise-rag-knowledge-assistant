# Security Incident Response Runbook
## Enterprise RAG Knowledge Assistant

---

## 1. Overview & Objectives

This runbook defines operational procedures for detecting, triaging, containing, eradicating, and recovering from security incidents targeting the **Enterprise RAG Knowledge Assistant**. 

The primary objectives are:
1. Minimizing enterprise data exposure and confidentiality breaches.
2. Rapidly containing active prompt injection, denial-of-service, or exfiltration attacks.
3. Preserving forensic evidence via structured correlation logs.
4. Restoring trusted operations with verified integrity.

---

## 2. Severity Classification Matrix

| Severity Level | Definition | Example Scenarios | Target Initial Response | Target Resolution |
| :--- | :--- | :--- | :--- | :--- |
| **SEV-1 (Critical)** | Active exploitation causing unauthorized data exfiltration, total service unavailability, or compromise of production database credentials. | • Production database credentials exposed.<br>• Verified cross-document data leakage.<br>• Unchecked prompt injection extracting proprietary enterprise documents. | < 15 minutes | < 4 hours |
| **SEV-2 (High)** | Degradation of critical security boundaries or confirmed compromise of non-production keys without verified data loss. | • External LLM API key leaked or revoked.<br>• Decompression bomb causing repeated OOM crashes on ingestion workers.<br>• Rate limiting evasion causing severe API latency spikes. | < 30 minutes | < 8 hours |
| **SEV-3 (Medium)** | Attempted attacks or isolated policy violations detected and successfully blocked by automated defenses. | • High-frequency prompt injection probes detected in query stream.<br>• Executable binary upload attempts rejected by validator.<br>• Multiple 401 unauthorized requests from a single IP. | < 2 hours | < 24 hours |
| **SEV-4 (Low)** | Minor anomalies or informational security events. | • Malformed request ID headers sanitized.<br>• Dependency CVE reported without active exploitability. | < 1 business day | Scheduled release |

---

## 3. Incident Playbooks

### Playbook 1: Leaked or Compromised API Key / Credentials
- **Trigger**: Compromised key detected via git secret scanner, external notification, or unauthorized usage spike in telemetry.
- **Immediate Actions**:
  1. **Identify the Scope**:
     - Check structured logs for the affected key identifier (`req_id`, IP addresses, user agent):
       ```bash
       grep "AUTHENTICATION_REQUIRED" /var/log/enterprise-rag/*.json
       ```
  2. **Rotate the Key**:
     - Generate a new cryptographically random key:
       ```bash
       python -c "import secrets; print(secrets.token_urlsafe(32))"
       ```
     - Update the secret in AWS Secrets Manager / Vault / Kubernetes Secret.
     - Trigger rolling deployment of application containers.
  3. **Revoke the Compromised Key**:
     - Remove the old key from `API_KEYS` list across all environments.
  4. **Post-Incident Audit**:
     - Inspect all queries executed under the compromised key during the exposure window.

---

### Playbook 2: Active Prompt Injection / System Prompt Extraction
- **Trigger**: Detection of adversarial queries in logs or anomalous responses evading grounding constraints.
- **Immediate Actions**:
  1. **Correlate the Incident via Request ID**:
     - Locate the request trace in the structured log stream:
       ```bash
       grep "<request_id>" /var/log/enterprise-rag/app.json | jq .
       ```
  2. **Inspect Retrieved Chunks & Completions**:
     - Check whether the injection originated from:
       - User query string (`query` field in request body).
       - Ingested document content retrieved in context (`assembled.formatted_text`).
  3. **Containment**:
     - If injection originated from an ingested document:
       - Immediately delete or quarantine the malicious document using `DELETE /api/v1/documents/{id}`.
       - Verify deletion cascaded to `document_chunks` table.
     - If injection originated from an authenticated user/key:
       - Revoke client API key or apply IP block at reverse proxy edge.
  4. **Verification**:
     - Replay the query in an isolated test environment against `tests/security/test_prompt_injection.py` to verify defense.

---

### Playbook 3: Cross-Document Data Leakage
- **Trigger**: User reports receiving evidence or citations belonging to another document ID.
- **Immediate Actions**:
  1. **Triage & Reproduce**:
     - Inspect the request payload: verify whether `document_id` filter was provided in the search or ask request.
     - Review the SQL execution logs for the reported request ID:
       ```bash
       grep "<request_id>" /var/log/enterprise-rag/app.json | grep "document_id"
       ```
  2. **Verify Database Scoping**:
     - Confirm that `DocumentChunk.document_id == target_document_id` was applied in the WHERE clause.
  3. **Containment**:
     - If a bug is confirmed in query construction, immediately disable the affected endpoint or enable fallback filtering in `HybridRetriever`.
  4. **Impact Assessment**:
     - Determine what document contents were exposed to the requesting principal.
     - Issue breach notification according to regulatory requirements (e.g. GDPR, HIPAA, DPDP Act 2023).

---

### Playbook 4: Ingestion Denial-of-Service (Decompression Bomb / PDF Stall)
- **Trigger**: Worker pod memory spikes to 100%, triggering OOM-Killed alerts during document upload.
- **Immediate Actions**:
  1. **Identify the File**:
     - Retrieve file hash and filename from the upload event log immediately preceding the crash.
  2. **Validate Safety Limits**:
     - Check whether the file bypassed `MAX_DECOMPRESSED_BYTES` (50MB) or `MAX_PDF_PAGES` (500).
  3. **Quarantine Payload**:
     - Extract raw payload bytes from staging bucket into secure analysis sandbox for inspection.
  4. **Adjust Thresholds**:
     - If necessary, reduce `MAX_DECOMPRESSED_BYTES` or `MAX_UPLOAD_SIZE_MB` via environment configuration and restart workers.

---

## 4. Evidence Preservation & Forensic Logging

1. **Correlation Key**: All log lines, exception traces, and metrics are bound by `X-Request-ID`.
2. **Log Immobility**: In production, forward structured JSON logs directly to an immutable log management system (e.g., Elasticsearch, AWS CloudWatch, Datadog) with tamper-evident retention policies.
3. **Redaction Assurance**: Before exporting forensic logs for external review, verify that `SafeLogRedactor` has stripped all credentials and customer private keys.

---

## 5. Post-Incident Review (PIR)

Within 48 hours of resolving any SEV-1 or SEV-2 incident, the engineering lead must conduct a blameless Post-Incident Review covering:
1. **Root Cause Analysis (RCA)**: The underlying technical failure or configuration gap.
2. **Detection Gap**: Why automated tests or monitoring did not catch the issue proactively.
3. **Timeline**: Comprehensive event timeline from first exploit attempt to full containment.
4. **Action Items**: Mandatory engineering tickets added to the security backlog with assigned owners and deadlines.

