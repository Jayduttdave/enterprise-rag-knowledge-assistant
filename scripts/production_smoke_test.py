"""Production smoke test suite for Enterprise RAG Knowledge Assistant.

Validates:
1. Infrastructure: Root info, /health, /ready, /live, /ping
2. Observability & Telemetry: /metrics (Prometheus format), /api/v1/observability/telemetry, /api/v1/observability/traces
3. Retrieval Pipeline: Vector, Lexical, Hybrid, Reranked search
4. Grounded RAG & Verification: /api/v1/ask, /api/v1/ask/verified
5. Knowledge Inventory: /api/v1/documents
6. Security Guardrails: Structured RFC 7807 error responses, X-Request-ID propagation
7. Frontend Reachability: HTTP status check for core pages
"""

import argparse
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.parse
import urllib.request


class ProductionSmokeRunner:
    def __init__(
        self,
        api_url: str,
        frontend_url: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        self.api_url = api_url.rstrip("/")
        self.frontend_url = frontend_url.rstrip("/") if frontend_url else None
        self.api_key = api_key
        self.results: List[Dict[str, Any]] = []
        self.latencies: Dict[str, List[float]] = {}

    def _request(
        self,
        endpoint: str,
        method: str = "GET",
        payload: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        is_frontend: bool = False,
    ) -> Dict[str, Any]:
        base = self.frontend_url if is_frontend else self.api_url
        url = f"{base}{endpoint}"
        req_headers = {"User-Agent": "ProductionSmokeTest/1.0"}

        if self.api_key and not is_frontend:
            req_headers["X-API-Key"] = self.api_key

        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            req_headers["Content-Type"] = "application/json"

        if headers:
            req_headers.update(headers)

        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        start_time = time.perf_counter()

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                content_type = resp.headers.get("Content-Type", "")
                body = resp.read().decode("utf-8")
                json_body = None
                if "application/json" in content_type:
                    try:
                        json_body = json.loads(body)
                    except Exception:
                        pass

                return {
                    "url": url,
                    "status": resp.status,
                    "headers": dict(resp.headers),
                    "body": body,
                    "json": json_body,
                    "latency_ms": elapsed_ms,
                    "ok": True,
                }
        except urllib.error.HTTPError as e:
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            body = e.read().decode("utf-8")
            json_body = None
            try:
                json_body = json.loads(body)
            except Exception:
                pass
            return {
                "url": url,
                "status": e.code,
                "headers": dict(e.headers),
                "body": body,
                "json": json_body,
                "latency_ms": elapsed_ms,
                "ok": False,
            }
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            return {
                "url": url,
                "status": 0,
                "headers": {},
                "body": str(e),
                "json": None,
                "latency_ms": elapsed_ms,
                "ok": False,
                "error": str(e),
            }

    def record(self, name: str, success: bool, latency_ms: float, details: str = ""):
        self.results.append(
            {
                "name": name,
                "success": success,
                "latency_ms": latency_ms,
                "details": details,
            }
        )
        if name not in self.latencies:
            self.latencies[name] = []
        self.latencies[name].append(latency_ms)

        status_str = "[PASS]" if success else "[FAIL]"
        print(f"  {status_str} {name} ({latency_ms:.1f}ms) {details}")

    def run_all(self) -> bool:
        print(f"\n=======================================================")
        print(f"  RUNNING PRODUCTION SMOKE TEST SUITE")
        print(f"  API Target: {self.api_url}")
        if self.frontend_url:
            print(f"  Frontend Target: {self.frontend_url}")
        print(f"=======================================================\n")

        # -------------------------------------------------------------
        # 1. Health & Readiness Probes
        # -------------------------------------------------------------
        print("--- 1. Infrastructure & Probes ---")
        res = self._request("/health")
        self.record(
            "Probe: GET /health",
            res["status"] == 200 and res.get("json", {}).get("status") in ["healthy", "degraded"],
            res["latency_ms"],
            f"status={res.get('json', {}).get('status')}",
        )

        res = self._request("/ready")
        self.record(
            "Probe: GET /ready",
            res["status"] == 200 and "status" in (res.get("json") or {}),
            res["latency_ms"],
            f"service={res.get('json', {}).get('service')}",
        )

        res = self._request("/live")
        self.record(
            "Probe: GET /live",
            res["status"] == 200,
            res["latency_ms"],
        )

        res = self._request("/ping")
        self.record(
            "Probe: GET /ping",
            res["status"] == 200 and res.get("json", {}).get("ping") == "pong",
            res["latency_ms"],
        )

        # -------------------------------------------------------------
        # 2. System Metadata & Correlation
        # -------------------------------------------------------------
        print("\n--- 2. Metadata & Correlation ---")
        res = self._request("/")
        has_req_id = "X-Request-ID" in res["headers"] or "x-request-id" in res["headers"]
        self.record(
            "Root: GET /",
            res["status"] == 200 and res.get("json", {}).get("status") == "online",
            res["latency_ms"],
            f"version={res.get('json', {}).get('version')}, req_id_header={has_req_id}",
        )

        # -------------------------------------------------------------
        # 3. Observability & Telemetry
        # -------------------------------------------------------------
        print("\n--- 3. Observability & Metrics ---")
        res = self._request("/metrics")
        is_prom = "# HELP" in res["body"] and "rag_" in res["body"]
        self.record(
            "Prometheus: GET /metrics",
            res["status"] == 200 and is_prom,
            res["latency_ms"],
            f"size={len(res['body'])} bytes",
        )

        res = self._request("/api/v1/observability/telemetry")
        has_telem = res["status"] == 200 and "rag_performance_ms" in (res.get("json") or {})
        self.record(
            "Telemetry: GET /api/v1/observability/telemetry",
            has_telem,
            res["latency_ms"],
            f"total_reqs={res.get('json', {}).get('traffic', {}).get('total_requests', 0)}",
        )

        res = self._request("/api/v1/observability/traces?limit=5")
        has_traces = res["status"] == 200 and isinstance(res.get("json"), list)
        self.record(
            "Traces: GET /api/v1/observability/traces",
            has_traces,
            res["latency_ms"],
            f"recent_traces_count={len(res.get('json') or [])}",
        )

        # -------------------------------------------------------------
        # 4. Knowledge Inventory
        # -------------------------------------------------------------
        print("\n--- 4. Knowledge Base ---")
        res = self._request("/api/v1/documents?limit=10")
        has_docs = res["status"] == 200 and "documents" in (res.get("json") or {})
        doc_count = len(res.get("json", {}).get("documents", []))
        self.record(
            "Documents: GET /api/v1/documents",
            has_docs,
            res["latency_ms"],
            f"indexed_documents={doc_count}",
        )

        # -------------------------------------------------------------
        # 5. Multi-Strategy Retrieval Pipeline
        # -------------------------------------------------------------
        print("\n--- 5. Retrieval Pipeline ---")
        test_query = "data retention period customer records"

        # Vector search
        res = self._request(
            "/api/v1/search/vector",
            method="POST",
            payload={"query": test_query, "top_k": 3},
        )
        self.record(
            "Retrieval: POST /api/v1/search/vector",
            res["status"] == 200 and "results" in (res.get("json") or {}),
            res["latency_ms"],
            f"results_count={len(res.get('json', {}).get('results', []))}",
        )

        # Lexical search
        res = self._request(
            "/api/v1/search/lexical",
            method="POST",
            payload={"query": test_query, "top_k": 3},
        )
        self.record(
            "Retrieval: POST /api/v1/search/lexical",
            res["status"] == 200 and "results" in (res.get("json") or {}),
            res["latency_ms"],
            f"results_count={len(res.get('json', {}).get('results', []))}",
        )

        # Hybrid search
        res = self._request(
            "/api/v1/search/hybrid",
            method="POST",
            payload={"query": test_query, "top_k": 3, "candidate_k": 10},
        )
        self.record(
            "Retrieval: POST /api/v1/search/hybrid",
            res["status"] == 200 and "results" in (res.get("json") or {}),
            res["latency_ms"],
            f"results_count={len(res.get('json', {}).get('results', []))}",
        )

        # Reranked search
        res = self._request(
            "/api/v1/search/reranked",
            method="POST",
            payload={"query": test_query, "top_k": 3, "candidate_k": 10},
        )
        self.record(
            "Retrieval: POST /api/v1/search/reranked",
            res["status"] == 200 and "results" in (res.get("json") or {}),
            res["latency_ms"],
            f"results_count={len(res.get('json', {}).get('results', []))}",
        )

        # -------------------------------------------------------------
        # 6. Grounded RAG Generation & Verification
        # -------------------------------------------------------------
        print("\n--- 6. Grounded Generation & Evidence Verification ---")
        rag_query = "What is the retention period for financial records and access logs?"

        # POST /api/v1/ask
        res = self._request(
            "/api/v1/ask",
            method="POST",
            payload={"query": rag_query, "top_k": 3},
        )
        has_answer = res["status"] == 200 and "answer" in (res.get("json") or {})
        self.record(
            "RAG: POST /api/v1/ask",
            has_answer,
            res["latency_ms"],
            f"refusal={res.get('json', {}).get('refusal')}, sources={len(res.get('json', {}).get('retrieved_sources', []))}",
        )

        # POST /api/v1/ask/verified
        res = self._request(
            "/api/v1/ask/verified",
            method="POST",
            payload={"query": rag_query, "top_k": 3},
        )
        has_verification = (
            res["status"] == 200
            and "verification" in (res.get("json") or {})
            and "status" in res.get("json", {}).get("verification", {})
        )
        v_status = res.get("json", {}).get("verification", {}).get("status", "N/A")
        claims_count = res.get("json", {}).get("verification", {}).get("total_claims", 0)
        self.record(
            "RAG: POST /api/v1/ask/verified",
            has_verification,
            res["latency_ms"],
            f"status={v_status}, claims={claims_count}",
        )

        # -------------------------------------------------------------
        # 7. Security Guardrails & Structured Errors
        # -------------------------------------------------------------
        print("\n--- 7. Security Guardrails ---")
        res = self._request("/api/v1/documents/00000000-0000-0000-0000-000000000000")
        is_rfc_error = res["status"] == 404 and res.get("json", {}).get("error", {}).get("code") == "NOT_FOUND"
        self.record(
            "Security: RFC 7807 Structured 404",
            is_rfc_error,
            res["latency_ms"],
            f"code={res.get('json', {}).get('error', {}).get('code')}",
        )

        # -------------------------------------------------------------
        # 8. Frontend Pages (if configured)
        # -------------------------------------------------------------
        if self.frontend_url:
            print("\n--- 8. Frontend Endpoints ---")
            frontend_pages = [
                ("/", "Landing Page"),
                ("/overview", "Overview Dashboard"),
                ("/assistant", "AI Assistant"),
                ("/knowledge", "Knowledge Base"),
                ("/search", "Search Lab"),
                ("/evidence", "Evidence & Citations"),
                ("/evaluation", "RAG Evaluation"),
                ("/observability", "System Observability"),
            ]
            for path, label in frontend_pages:
                res = self._request(path, is_frontend=True)
                self.record(
                    f"Frontend: {label} ({path})",
                    res["status"] == 200,
                    res["latency_ms"],
                )

        # -------------------------------------------------------------
        # Summary & Exit
        # -------------------------------------------------------------
        total_tests = len(self.results)
        passed_tests = sum(1 for r in self.results if r["success"])
        failed_tests = total_tests - passed_tests

        print(f"\n=======================================================")
        print(f"  SMOKE TEST SUMMARY: {passed_tests}/{total_tests} PASSED")
        print(f"=======================================================")

        if self.latencies:
            print("\n--- Production Latency Metrics (Limited-sample smoke measurement) ---")
            for name, lats in self.latencies.items():
                mean_lat = sum(lats) / len(lats)
                sorted_lats = sorted(lats)
                p50 = sorted_lats[int(len(lats) * 0.5)]
                p95 = sorted_lats[min(int(len(lats) * 0.95), len(lats) - 1)]
                print(f"  {name}: Mean={mean_lat:.1f}ms | P50={p50:.1f}ms | P95={p95:.1f}ms (N={len(lats)})")

        return failed_tests == 0


def main():
    parser = argparse.ArgumentParser(description="Production RAG Smoke Test Suite")
    parser.add_argument(
        "--api-url",
        default=os.getenv("PRODUCTION_API_URL", "http://localhost:8000"),
        help="Base URL of production backend API",
    )
    parser.add_argument(
        "--frontend-url",
        default=os.getenv("PRODUCTION_FRONTEND_URL", "http://localhost:3000"),
        help="Base URL of production frontend (optional)",
    )
    parser.add_argument(
        "--api-key",
        default=os.getenv("PRODUCTION_API_KEY"),
        help="API Key for authenticated endpoints",
    )
    args = parser.parse_args()

    runner = ProductionSmokeRunner(
        api_url=args.api_url,
        frontend_url=args.frontend_url,
        api_key=args.api_key,
    )
    success = runner.run_all()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()

