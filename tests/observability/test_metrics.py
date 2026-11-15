"""Tests for in-memory metrics primitives, percentiles, and Prometheus format."""

import pytest
from app.observability.metrics import Counter, Gauge, Histogram, MetricsRegistry


def test_counter_behavior():
    """Verify Counter increments and label partitions."""
    c = Counter("test_counter", "Test description", ["method", "status"])
    assert c.get({"method": "POST", "status": "200"}) == 0.0

    c.inc(labels={"method": "POST", "status": "200"})
    c.inc(amount=2.5, labels={"method": "POST", "status": "200"})
    assert c.get({"method": "POST", "status": "200"}) == 3.5

    # Different label partition
    c.inc(labels={"method": "GET", "status": "404"})
    assert c.get({"method": "GET", "status": "404"}) == 1.0

    # Negative increment rejected
    with pytest.raises(ValueError):
        c.inc(amount=-1.0)


def test_gauge_behavior():
    """Verify Gauge set, inc, dec, and retrieve."""
    g = Gauge("test_gauge", "Test gauge description")
    assert g.get() == 0.0

    g.set(42.0)
    assert g.get() == 42.0

    g.inc(5.0)
    assert g.get() == 47.0

    g.dec(10.0)
    assert g.get() == 37.0


def test_histogram_percentile_calculation():
    """Verify Histogram observation, buckets, and percentile calculations."""
    h = Histogram(
        "test_latency",
        "Test latency in seconds",
        buckets=(0.01, 0.05, 0.1, 0.5, 1.0),
        reservoir_size=100,
    )

    # Observe known values: 10, 20, 30, ... 100 ms (0.01 to 0.10s)
    for i in range(1, 101):
        h.observe(i * 0.001)

    stats = h.get_stats()
    assert stats["count"] == 100
    assert 0.045 <= stats["p50"] <= 0.055
    assert 0.090 <= stats["p90"] <= 0.095
    assert 0.094 <= stats["p95"] <= 0.098
    assert stats["p99"] >= 0.098


def test_prometheus_exposition_format():
    """Verify that to_prometheus_format generates standard compliant text."""
    reg = MetricsRegistry()
    reg.requests_total.inc(labels={"method": "POST", "route": "/api/v1/ask", "status": "200"})
    reg.request_duration_seconds.observe(0.125, labels={"route": "/api/v1/ask"})
    reg.database_connected.set(1.0)

    prom_text = reg.to_prometheus_format()

    assert "# HELP rag_requests_total" in prom_text
    assert "# TYPE rag_requests_total counter" in prom_text
    assert 'rag_requests_total{method="POST",route="/api/v1/ask",status="200"} 1.0' in prom_text

    assert "# HELP rag_request_duration_seconds" in prom_text
    assert "# TYPE rag_request_duration_seconds histogram" in prom_text
    assert 'rag_request_duration_seconds_bucket{le="0.25",route="/api/v1/ask"} 1.0' in prom_text
    assert 'rag_request_duration_seconds_count{route="/api/v1/ask"} 1' in prom_text

    assert "# HELP rag_database_connected" in prom_text
    assert "rag_database_connected 1.0" in prom_text


def test_telemetry_snapshot_structure():
    """Verify structured telemetry snapshot dictionary computation."""
    reg = MetricsRegistry()
    reg.requests_total.inc(labels={"method": "GET", "route": "/api/v1/search", "status": "200"})
    reg.requests_total.inc(labels={"method": "POST", "route": "/api/v1/ask", "status": "422"})
    reg.retrieval_requests_total.inc(labels={"strategy": "hybrid"})
    reg.retrieval_results_total.inc(amount=5.0, labels={"strategy": "hybrid"})
    reg.claims_total.inc(labels={"status": "supported"})
    reg.claims_total.inc(labels={"status": "unsupported"})
    reg.citations_total.inc(labels={"validity": "valid"})

    snap = reg.get_telemetry_snapshot()

    assert "uptime_seconds" in snap
    assert snap["traffic"]["total_requests"] == 2
    assert snap["traffic"]["successful_requests"] == 1
    assert snap["traffic"]["failed_requests"] == 1
    assert snap["traffic"]["error_rate_pct"] == 50.0

    assert "hybrid" in snap["retrieval_strategies"]
    assert snap["retrieval_strategies"]["hybrid"]["requests"] == 1
    assert snap["retrieval_strategies"]["hybrid"]["total_results"] == 5

    assert snap["rag_quality"]["total_claims"] == 2
    assert snap["rag_quality"]["supported_claim_ratio"] == 0.5
    assert snap["rag_quality"]["citation_validity_rate"] == 1.0

