"""API integration tests for /metrics and /api/v1/observability endpoints."""

import pytest
from httpx import AsyncClient
from app.observability.metrics import metrics
from app.observability.tracing import RequestTrace, trace_buffer


@pytest.mark.asyncio
async def test_get_metrics_endpoint(async_client: AsyncClient):
    """Verify GET /metrics returns standard Prometheus text exposition."""
    resp = await async_client.get("/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers["content-type"]

    body = resp.text
    assert "# HELP rag_requests_total" in body
    assert "# TYPE rag_requests_total counter" in body
    assert "# HELP rag_database_connected" in body


@pytest.mark.asyncio
async def test_get_telemetry_endpoint(async_client: AsyncClient):
    """Verify GET /api/v1/observability/telemetry returns structured operational metrics."""
    resp = await async_client.get("/api/v1/observability/telemetry")
    assert resp.status_code == 200

    data = resp.json()
    assert "uptime_seconds" in data
    assert "traffic" in data
    assert "rag_performance_ms" in data
    assert "rag_quality" in data
    assert "retrieval_strategies" in data
    assert "system_health" in data

    traffic = data["traffic"]
    assert "total_requests" in traffic
    assert "latency_ms" in traffic
    assert "p50" in traffic["latency_ms"]
    assert "p95" in traffic["latency_ms"]


@pytest.mark.asyncio
async def test_traces_lifecycle_and_lookup(async_client: AsyncClient):
    """Verify trace recording, list, and single trace lookup by ID."""
    # Record a known synthetic trace into the buffer
    trace_id = "test-trace-id-abc-123"
    trace_buffer.record(
        RequestTrace(
            request_id=trace_id,
            method="POST",
            route="/api/v1/ask",
            status_code=200,
            duration_ms=124.5,
            stage_latencies={"retrieval_ms": 25.0, "generation_ms": 90.0},
            rag_metadata={"sources_count": 3, "provider": "mock"},
        )
    )

    # 1. List traces
    list_resp = await async_client.get("/api/v1/observability/traces?limit=10")
    assert list_resp.status_code == 200
    traces = list_resp.json()
    assert isinstance(traces, list)
    assert any(t["request_id"] == trace_id for t in traces)

    # 2. Get trace by specific ID
    detail_resp = await async_client.get(f"/api/v1/observability/traces/{trace_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["request_id"] == trace_id
    assert detail["route"] == "/api/v1/ask"
    assert detail["duration_ms"] == 124.5
    assert detail["stage_latencies"]["retrieval_ms"] == 25.0

    # 3. Nonexistent trace returns 404
    not_found_resp = await async_client.get("/api/v1/observability/traces/nonexistent-id-999")
    assert not_found_resp.status_code == 404


@pytest.mark.asyncio
async def test_reset_telemetry_endpoint(async_client: AsyncClient):
    """Verify POST /api/v1/observability/reset clears in-memory state."""
    # Seed a metric
    metrics.requests_total.inc(labels={"method": "GET", "route": "/ping", "status": "200"})
    trace_buffer.record(
        RequestTrace(
            request_id="seed-req",
            method="GET",
            route="/ping",
            status_code=200,
            duration_ms=2.0,
        )
    )

    reset_resp = await async_client.post("/api/v1/observability/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["status"] == "telemetry_reset_successful"

    # Traces should now be empty or only contain the reset request itself
    list_resp = await async_client.get("/api/v1/observability/traces")
    traces = list_resp.json()
    # "seed-req" must be gone
    assert not any(t["request_id"] == "seed-req" for t in traces)

