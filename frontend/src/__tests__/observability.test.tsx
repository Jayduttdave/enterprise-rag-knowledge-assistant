import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import ObservabilityPage from "../app/observability/page";
import { ThemeProvider } from "../components/theme/ThemeProvider";
import { ReactQueryProvider } from "../components/providers/ReactQueryProvider";
import { observabilityApi } from "../lib/api";
import { DEMO_TELEMETRY, DEMO_TRACES } from "../lib/demo/demoData";

vi.mock("../lib/api", () => ({
  observabilityApi: {
    getTelemetry: vi.fn(),
    getTraces: vi.fn(),
    getTraceById: vi.fn(),
  },
}));

function renderObservability() {
  return render(
    <ThemeProvider>
      <ReactQueryProvider>
        <ObservabilityPage />
      </ReactQueryProvider>
    </ThemeProvider>
  );
}

describe("ObservabilityPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders live system telemetry and KPI metrics when API succeeds", async () => {
    const liveMock = { ...DEMO_TELEMETRY, uptime_seconds: 500000 };
    vi.mocked(observabilityApi.getTelemetry).mockResolvedValue(liveMock);
    vi.mocked(observabilityApi.getTraces).mockResolvedValue([...DEMO_TRACES]);

    renderObservability();

    await waitFor(() => {
      expect(screen.getByText("System Observability & Monitoring")).toBeInTheDocument();
      expect(screen.getByText("LIVE SYSTEM DATA")).toBeInTheDocument();
    });

    // Check KPIs
    expect(screen.getByText("Total Traffic")).toBeInTheDocument();
    expect(screen.getByText("Request Latency")).toBeInTheDocument();
    expect(screen.getByText("PostgreSQL + pgvector")).toBeInTheDocument();
    expect(screen.getByText("Security Guardrails")).toBeInTheDocument();

    // Check RAG Stage latencies
    expect(screen.getByText("RAG Pipeline Stage Latencies")).toBeInTheDocument();
    expect(screen.getByText("1. Candidate Retrieval")).toBeInTheDocument();
    expect(screen.getByText("2. Cross-Encoder Rerank")).toBeInTheDocument();
    expect(screen.getByText("3. Context Assembly")).toBeInTheDocument();
    expect(screen.getByText("4. LLM Generation")).toBeInTheDocument();
    expect(screen.getByText("5. Claim Verification")).toBeInTheDocument();

    // Check RAG Quality signals
    expect(screen.getByText("RAG Quality Telemetry")).toBeInTheDocument();
    expect(screen.getByText("Citation Validity Rate")).toBeInTheDocument();
    expect(screen.getByText("Supported Claim Ratio")).toBeInTheDocument();

    // Check strategy breakdown
    expect(screen.getByText("Retrieval Strategy Breakdown")).toBeInTheDocument();
  });

  it("falls back to demo data badge when live API fails", async () => {
    vi.mocked(observabilityApi.getTelemetry).mockRejectedValue(new Error("Network Error"));
    vi.mocked(observabilityApi.getTraces).mockRejectedValue(new Error("Network Error"));

    renderObservability();

    await waitFor(() => {
      expect(screen.getByText("DEMO / FALLBACK DATA")).toBeInTheDocument();
    });
  });

  it("filters traces by request ID or route", async () => {
    vi.mocked(observabilityApi.getTelemetry).mockResolvedValue(DEMO_TELEMETRY);
    vi.mocked(observabilityApi.getTraces).mockResolvedValue(DEMO_TRACES);

    renderObservability();

    await waitFor(() => {
      expect(screen.getByText("req-trace-demo-001")).toBeInTheDocument();
    });

    const searchInput = screen.getByPlaceholderText(/Search by Request ID/i);
    fireEvent.change(searchInput, { target: { value: "req-trace-demo-003" } });

    expect(screen.getByText("req-trace-demo-003")).toBeInTheDocument();
    expect(screen.queryByText("req-trace-demo-001")).not.toBeInTheDocument();
  });

  it("opens request trace inspector drawer on row click", async () => {
    vi.mocked(observabilityApi.getTelemetry).mockResolvedValue(DEMO_TELEMETRY);
    vi.mocked(observabilityApi.getTraces).mockResolvedValue(DEMO_TRACES);

    renderObservability();

    await waitFor(() => {
      expect(screen.getByText("req-trace-demo-001")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("req-trace-demo-001"));

    await waitFor(() => {
      expect(screen.getByText("Request Trace Inspector")).toBeInTheDocument();
      expect(screen.getByText("X-Request-ID (ContextVar)")).toBeInTheDocument();
      expect(screen.getByText("Pipeline Stage Breakdown")).toBeInTheDocument();
      expect(screen.getByText("Raw Trace JSON")).toBeInTheDocument();
    });
  });

  it("shows honest empty state when live traffic count is 0", async () => {
    const zeroTelemetry = {
      ...DEMO_TELEMETRY,
      traffic: {
        ...DEMO_TELEMETRY.traffic,
        total_requests: 0,
        successful_requests: 0,
        failed_requests: 0,
      },
    };
    vi.mocked(observabilityApi.getTelemetry).mockResolvedValue(zeroTelemetry);
    vi.mocked(observabilityApi.getTraces).mockResolvedValue([]);

    renderObservability();

    await waitFor(() => {
      expect(screen.getByText("No Operational Traffic Recorded Yet")).toBeInTheDocument();
      expect(screen.getByText("Switch to Demo Benchmark View")).toBeInTheDocument();
    });
  });
});
