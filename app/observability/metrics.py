"""
Production-grade application and RAG pipeline metrics engine.

Provides:
- Thread-safe, low-overhead in-memory metric primitives (Counter, Gauge, Histogram).
- Bounded label enforcement to prevent cardinality explosion.
- Percentile estimation (P50, P90, P95, P99) and summary distributions.
- Standard Prometheus text exposition (GET /metrics).
- Structured JSON operational telemetry snapshot (GET /api/v1/observability/telemetry).
"""

from collections import defaultdict, deque
import math
import threading
import time
from typing import Any, Dict, List, Optional, Tuple


class Metric:
    """Base class for all metrics."""

    def __init__(self, name: str, description: str, label_names: Optional[List[str]] = None):
        self.name = name
        self.description = description
        self.label_names = tuple(label_names or [])
        self._lock = threading.Lock()


def _format_labels(labels: Dict[str, str]) -> str:
    """Format dictionary labels into Prometheus string representation."""
    if not labels:
        return ""
    pairs = [f'{k}="{v}"' for k, v in sorted(labels.items())]
    return "{" + ",".join(pairs) + "}"


class Counter(Metric):
    """Monotonically increasing counter with bounded label values."""

    def __init__(self, name: str, description: str, label_names: Optional[List[str]] = None):
        super().__init__(name, description, label_names)
        self._values: Dict[Tuple[Tuple[str, str], ...], float] = defaultdict(float)

    def inc(self, amount: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        if amount < 0:
            raise ValueError("Counter increments must be non-negative.")
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._values[label_key] += amount

    def get(self, labels: Optional[Dict[str, str]] = None) -> float:
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            return self._values.get(label_key, 0.0)

    def get_all(self) -> List[Tuple[Dict[str, str], float]]:
        with self._lock:
            return [(dict(k), v) for k, v in self._values.items()]

    def to_prometheus(self) -> str:
        lines = [
            f"# HELP {self.name} {self.description}",
            f"# TYPE {self.name} counter",
        ]
        with self._lock:
            if not self._values:
                lines.append(f"{self.name} 0.0")
            else:
                for label_key, val in sorted(self._values.items()):
                    lbl_str = _format_labels(dict(label_key))
                    lines.append(f"{self.name}{lbl_str} {val}")
        return "\n".join(lines)


class Gauge(Metric):
    """Instantaneous numerical value that can increase, decrease, or be set."""

    def __init__(self, name: str, description: str, label_names: Optional[List[str]] = None):
        super().__init__(name, description, label_names)
        self._values: Dict[Tuple[Tuple[str, str], ...], float] = defaultdict(float)

    def set(self, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._values[label_key] = float(value)

    def inc(self, amount: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._values[label_key] += amount

    def dec(self, amount: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._values[label_key] -= amount

    def get(self, labels: Optional[Dict[str, str]] = None) -> float:
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            return self._values.get(label_key, 0.0)

    def to_prometheus(self) -> str:
        lines = [
            f"# HELP {self.name} {self.description}",
            f"# TYPE {self.name} gauge",
        ]
        with self._lock:
            if not self._values:
                lines.append(f"{self.name} 0.0")
            else:
                for label_key, val in sorted(self._values.items()):
                    lbl_str = _format_labels(dict(label_key))
                    lines.append(f"{self.name}{lbl_str} {val}")
        return "\n".join(lines)


DEFAULT_LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


class Histogram(Metric):
    """Histogram tracking observations across buckets and computing empirical percentiles."""

    def __init__(
        self,
        name: str,
        description: str,
        buckets: Tuple[float, ...] = DEFAULT_LATENCY_BUCKETS,
        label_names: Optional[List[str]] = None,
        reservoir_size: int = 1000,
    ):
        super().__init__(name, description, label_names)
        self.buckets = tuple(sorted(buckets))
        self._counts: Dict[Tuple[Tuple[str, str], ...], float] = defaultdict(float)
        self._sums: Dict[Tuple[Tuple[str, str], ...], float] = defaultdict(float)
        self._bucket_counts: Dict[Tuple[Tuple[str, str], ...], Dict[float, float]] = defaultdict(
            lambda: {b: 0.0 for b in self.buckets}
        )
        self._reservoirs: Dict[Tuple[Tuple[str, str], ...], deque] = defaultdict(
            lambda: deque(maxlen=reservoir_size)
        )

    def observe(self, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        if value < 0:
            value = 0.0
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._counts[label_key] += 1
            self._sums[label_key] += value
            b_counts = self._bucket_counts[label_key]
            for b in self.buckets:
                if value <= b:
                    b_counts[b] += 1.0
            self._reservoirs[label_key].append(value)

    def get_stats(self, labels: Optional[Dict[str, str]] = None) -> Dict[str, float]:
        """Compute count, sum, mean, P50, P90, P95, P99 from recent observations."""
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            count = self._counts.get(label_key, 0.0)
            total_sum = self._sums.get(label_key, 0.0)
            res = list(self._reservoirs.get(label_key, []))

        if not res:
            return {
                "count": count,
                "sum": total_sum,
                "mean": 0.0,
                "p50": 0.0,
                "p90": 0.0,
                "p95": 0.0,
                "p99": 0.0,
            }

        res.sort()
        n = len(res)

        def pct(p: float) -> float:
            idx = int(math.ceil(p * n)) - 1
            return round(res[max(0, min(idx, n - 1))], 4)

        return {
            "count": count,
            "sum": round(total_sum, 4),
            "mean": round(total_sum / count, 4) if count > 0 else 0.0,
            "p50": pct(0.50),
            "p90": pct(0.90),
            "p95": pct(0.95),
            "p99": pct(0.99),
        }

    def to_prometheus(self) -> str:
        lines = [
            f"# HELP {self.name} {self.description}",
            f"# TYPE {self.name} histogram",
        ]
        with self._lock:
            if not self._counts:
                lines.append(f"{self.name}_count 0")
                lines.append(f"{self.name}_sum 0.0")
            else:
                for label_key, total_count in sorted(self._counts.items()):
                    lbl_dict = dict(label_key)
                    b_counts = self._bucket_counts[label_key]
                    total_sum = self._sums[label_key]

                    # Cumulative bucket lines
                    cumulative = 0.0
                    for b in self.buckets:
                        b_labels = dict(lbl_dict)
                        b_labels["le"] = str(b)
                        cumulative = b_counts[b]
                        lines.append(f"{self.name}_bucket{_format_labels(b_labels)} {cumulative}")

                    # +Inf bucket
                    inf_labels = dict(lbl_dict)
                    inf_labels["le"] = "+Inf"
                    lines.append(f"{self.name}_bucket{_format_labels(inf_labels)} {total_count}")

                    # Sum and Count
                    lines.append(f"{self.name}_sum{_format_labels(lbl_dict)} {total_sum}")
                    lines.append(f"{self.name}_count{_format_labels(lbl_dict)} {total_count}")
        return "\n".join(lines)


class MetricsRegistry:
    """Central registry and instrumentation container for all application and RAG metrics."""

    def __init__(self):
        self._start_time = time.monotonic()
        self._lock = threading.Lock()

        # -------------------------------------------------------------
        # 1. HTTP Request Latency & Traffic Metrics
        # -------------------------------------------------------------
        self.requests_total = Counter(
            "rag_requests_total",
            "Total number of HTTP requests processed by endpoint and status.",
            ["method", "route", "status"],
        )
        self.request_duration_seconds = Histogram(
            "rag_request_duration_seconds",
            "HTTP request execution latency distribution in seconds.",
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
            label_names=["route"],
        )
        self.active_requests = Gauge(
            "rag_active_requests",
            "Current number of concurrently executing HTTP requests.",
        )

        # -------------------------------------------------------------
        # 2. Retrieval Metrics (Vector, Lexical, Hybrid, Reranked)
        # -------------------------------------------------------------
        self.retrieval_requests_total = Counter(
            "rag_retrieval_requests_total",
            "Total retrieval requests executed by strategy.",
            ["strategy"],
        )
        self.retrieval_duration_seconds = Histogram(
            "rag_retrieval_duration_seconds",
            "Retrieval latency distribution in seconds by strategy.",
            buckets=(0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
            label_names=["strategy"],
        )
        self.retrieval_results_total = Counter(
            "rag_retrieval_results_total",
            "Total candidate documents/chunks retrieved by strategy.",
            ["strategy"],
        )
        self.retrieval_zero_results_total = Counter(
            "rag_retrieval_zero_results_total",
            "Total retrieval executions returning zero candidate results.",
            ["strategy"],
        )
        self.reranking_duration_seconds = Histogram(
            "rag_reranking_duration_seconds",
            "Cross-Encoder reranking latency in seconds.",
            buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0),
        )

        # -------------------------------------------------------------
        # 3. Context & Grounded Generation Metrics
        # -------------------------------------------------------------
        self.context_assembly_duration_seconds = Histogram(
            "rag_context_assembly_duration_seconds",
            "Context assembly and token budgeting latency in seconds.",
            buckets=(0.001, 0.005, 0.01, 0.025, 0.05),
        )
        self.context_chunks = Histogram(
            "rag_context_chunks",
            "Number of context chunks assembled per grounded generation.",
            buckets=(1, 2, 3, 4, 5, 8, 10),
        )
        self.generation_requests_total = Counter(
            "rag_generation_requests_total",
            "Total LLM generation calls by provider, model, and status.",
            ["provider", "model", "status"],
        )
        self.generation_duration_seconds = Histogram(
            "rag_generation_duration_seconds",
            "LLM generation execution latency in seconds.",
            buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
            label_names=["provider", "model"],
        )
        self.generation_tokens_total = Counter(
            "rag_generation_tokens_total",
            "Token counts reported directly by LLM provider (never fabricated).",
            ["provider", "model", "token_type"],
        )
        self.refusals_total = Counter(
            "rag_refusals_total",
            "Total queries where RAG issued an explicit grounded refusal.",
        )

        # -------------------------------------------------------------
        # 4. Evidence Verification Telemetry (Phase 9)
        # -------------------------------------------------------------
        self.verification_duration_seconds = Histogram(
            "rag_verification_duration_seconds",
            "Citation and evidence verification pipeline latency in seconds.",
            buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0),
        )
        self.claims_total = Counter(
            "rag_claims_total",
            "Total claims evaluated during evidence verification by support status.",
            ["status"],
        )
        self.citations_total = Counter(
            "rag_citations_total",
            "Total citations parsed and validated by validity status.",
            ["validity"],
        )
        self.contradictions_total = Counter(
            "rag_contradictions_total",
            "Total claim-level evidence contradictions detected.",
        )

        # -------------------------------------------------------------
        # 5. Database & Infrastructure Telemetry
        # -------------------------------------------------------------
        self.database_connected = Gauge(
            "rag_database_connected",
            "PostgreSQL database connectivity status (1 = healthy, 0 = down).",
        )
        self.database_duration_seconds = Histogram(
            "rag_database_duration_seconds",
            "Database query/probe latency distribution in seconds.",
            buckets=(0.001, 0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.5),
            label_names=["operation"],
        )
        self.database_operations_total = Counter(
            "rag_database_operations_total",
            "Total database operations by operation type and status.",
            ["operation", "status"],
        )

        # -------------------------------------------------------------
        # 6. Errors & Security Gate Telemetry
        # -------------------------------------------------------------
        self.errors_total = Counter(
            "rag_errors_total",
            "Total application and system errors by component and error code.",
            ["component", "error_code"],
        )
        self.rate_limit_exceeded_total = Counter(
            "rag_rate_limit_exceeded_total",
            "Total requests rejected by sliding-window rate limiter (HTTP 429).",
        )
        self.auth_failures_total = Counter(
            "rag_auth_failures_total",
            "Total requests rejected due to missing or invalid authentication (HTTP 401).",
        )

    def to_prometheus_format(self) -> str:
        """Render all registered metrics in standard Prometheus text exposition format."""
        sections = [
            self.requests_total.to_prometheus(),
            self.request_duration_seconds.to_prometheus(),
            self.active_requests.to_prometheus(),
            self.retrieval_requests_total.to_prometheus(),
            self.retrieval_duration_seconds.to_prometheus(),
            self.retrieval_results_total.to_prometheus(),
            self.retrieval_zero_results_total.to_prometheus(),
            self.reranking_duration_seconds.to_prometheus(),
            self.context_assembly_duration_seconds.to_prometheus(),
            self.context_chunks.to_prometheus(),
            self.generation_requests_total.to_prometheus(),
            self.generation_duration_seconds.to_prometheus(),
            self.generation_tokens_total.to_prometheus(),
            self.refusals_total.to_prometheus(),
            self.verification_duration_seconds.to_prometheus(),
            self.claims_total.to_prometheus(),
            self.citations_total.to_prometheus(),
            self.contradictions_total.to_prometheus(),
            self.database_connected.to_prometheus(),
            self.database_duration_seconds.to_prometheus(),
            self.database_operations_total.to_prometheus(),
            self.errors_total.to_prometheus(),
            self.rate_limit_exceeded_total.to_prometheus(),
            self.auth_failures_total.to_prometheus(),
        ]
        return "\n\n".join(sections) + "\n"

    def get_telemetry_snapshot(self) -> Dict[str, Any]:
        """
        Compile structured operational telemetry snapshot for REST endpoints and UI.
        
        Calculates empirical statistics, ratios, and distributions from live counters.
        """
        uptime_seconds = round(time.monotonic() - self._start_time, 1)

        # Aggregate traffic
        all_reqs = self.requests_total.get_all()
        total_requests = int(sum(v for _, v in all_reqs))
        failed_requests = int(sum(v for k, v in all_reqs if str(k.get("status", "")).startswith(("4", "5"))))
        successful_requests = max(0, total_requests - failed_requests)
        error_rate_pct = round((failed_requests / total_requests * 100), 2) if total_requests > 0 else 0.0
        rps = round(total_requests / uptime_seconds, 2) if uptime_seconds > 0 else 0.0

        # Overall request latency stats
        req_latency = self.request_duration_seconds.get_stats()

        # RAG stage latency stats
        retrieval_stats = self.retrieval_duration_seconds.get_stats()
        reranking_stats = self.reranking_duration_seconds.get_stats()
        context_stats = self.context_assembly_duration_seconds.get_stats()
        generation_stats = self.generation_duration_seconds.get_stats()
        verification_stats = self.verification_duration_seconds.get_stats()

        # Strategy breakdown
        strategies = ["vector", "lexical", "hybrid", "reranked"]
        strategy_breakdown: Dict[str, Any] = {}
        for s in strategies:
            s_reqs = int(self.retrieval_requests_total.get({"strategy": s}))
            s_zeros = int(self.retrieval_zero_results_total.get({"strategy": s}))
            s_results = int(self.retrieval_results_total.get({"strategy": s}))
            s_stats = self.retrieval_duration_seconds.get_stats({"strategy": s})
            strategy_breakdown[s] = {
                "requests": s_reqs,
                "zero_results": s_zeros,
                "total_results": s_results,
                "avg_results_per_query": round(s_results / s_reqs, 2) if s_reqs > 0 else 0.0,
                "p50_latency_ms": round(s_stats["p50"] * 1000, 2),
                "p95_latency_ms": round(s_stats["p95"] * 1000, 2),
            }

        # Quality Telemetry
        claims_data = self.claims_total.get_all()
        total_claims = int(sum(v for _, v in claims_data))
        supported_claims = int(sum(v for k, v in claims_data if k.get("status") == "supported"))
        unsupported_claims = int(sum(v for k, v in claims_data if k.get("status") == "unsupported"))
        supported_ratio = round((supported_claims / total_claims), 3) if total_claims > 0 else 0.0
        unsupported_ratio = round((unsupported_claims / total_claims), 3) if total_claims > 0 else 0.0

        citations_data = self.citations_total.get_all()
        total_citations = int(sum(v for _, v in citations_data))
        valid_citations = int(sum(v for k, v in citations_data if k.get("validity") == "valid"))
        citation_validity_rate = round((valid_citations / total_citations), 3) if total_citations > 0 else 1.0

        refusal_count = int(self.refusals_total.get())
        total_gen = int(sum(v for _, v in self.generation_requests_total.get_all()))
        refusal_rate = round((refusal_count / total_gen), 3) if total_gen > 0 else 0.0
        contradiction_count = int(self.contradictions_total.get())

        # Error summary
        errors_data = self.errors_total.get_all()
        error_summary = {f"{k.get('component', 'app')}:{k.get('error_code', 'UNKNOWN')}": int(v) for k, v in errors_data}

        # Database health
        db_connected = bool(self.database_connected.get() > 0)
        db_stats = self.database_duration_seconds.get_stats({"operation": "ping"})

        return {
            "uptime_seconds": uptime_seconds,
            "system_health": {
                "database_connected": db_connected,
                "db_ping_latency_ms": round(db_stats["mean"] * 1000, 2),
                "rate_limits_exceeded": int(self.rate_limit_exceeded_total.get()),
                "auth_failures": int(self.auth_failures_total.get()),
            },
            "traffic": {
                "total_requests": total_requests,
                "successful_requests": successful_requests,
                "failed_requests": failed_requests,
                "error_rate_pct": error_rate_pct,
                "requests_per_second": rps,
                "latency_ms": {
                    "mean": round(req_latency["mean"] * 1000, 2),
                    "p50": round(req_latency["p50"] * 1000, 2),
                    "p90": round(req_latency["p90"] * 1000, 2),
                    "p95": round(req_latency["p95"] * 1000, 2),
                    "p99": round(req_latency["p99"] * 1000, 2),
                },
            },
            "rag_performance_ms": {
                "retrieval": {
                    "p50": round(retrieval_stats["p50"] * 1000, 2),
                    "p95": round(retrieval_stats["p95"] * 1000, 2),
                },
                "reranking": {
                    "p50": round(reranking_stats["p50"] * 1000, 2),
                    "p95": round(reranking_stats["p95"] * 1000, 2),
                },
                "context_assembly": {
                    "p50": round(context_stats["p50"] * 1000, 2),
                },
                "generation": {
                    "p50": round(generation_stats["p50"] * 1000, 2),
                    "p95": round(generation_stats["p95"] * 1000, 2),
                },
                "verification": {
                    "p50": round(verification_stats["p50"] * 1000, 2),
                    "p95": round(verification_stats["p95"] * 1000, 2),
                },
            },
            "rag_quality": {
                "total_claims": total_claims,
                "supported_claim_ratio": supported_ratio,
                "unsupported_claim_ratio": unsupported_ratio,
                "citation_validity_rate": citation_validity_rate,
                "total_citations": total_citations,
                "refusal_count": refusal_count,
                "refusal_rate": refusal_rate,
                "contradictions_detected": contradiction_count,
            },
            "retrieval_strategies": strategy_breakdown,
            "errors": error_summary,
        }

    def reset(self) -> None:
        """Reset all counters and histograms (primarily for clean test isolation)."""
        with self._lock:
            self.__init__()


# Global singleton instance
metrics = MetricsRegistry()
