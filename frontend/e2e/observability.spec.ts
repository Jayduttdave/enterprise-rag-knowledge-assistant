import { test, expect } from "@playwright/test";

test.describe("Observability & Telemetry Dashboard (Phase 14)", () => {
  test("renders telemetry dashboard, pipeline stage latencies, quality signals, and trace inspector", async ({
    page,
  }) => {
    await page.goto("/observability");
    await expect(page.getByRole("heading", { name: "System Observability & Monitoring" })).toBeVisible();

    // Verify Telemetry Badge (either live or demo/fallback)
    const liveOrDemoBadge = page.locator("text=/LIVE SYSTEM DATA|DEMO \\/ FALLBACK DATA/");
    await expect(liveOrDemoBadge.first()).toBeVisible();

    // Verify Top KPI Cards
    await expect(page.getByText("Total Traffic")).toBeVisible();
    await expect(page.getByText("Request Latency")).toBeVisible();
    await expect(page.getByText("PostgreSQL + pgvector")).toBeVisible();
    await expect(page.getByText("Security Guardrails")).toBeVisible();

    // Verify RAG Pipeline Stage Latency Breakdown
    await expect(page.getByText("RAG Pipeline Stage Latencies")).toBeVisible();
    await expect(page.getByText("1. Candidate Retrieval")).toBeVisible();
    await expect(page.getByText("2. Cross-Encoder Rerank")).toBeVisible();
    await expect(page.getByText("3. Context Assembly")).toBeVisible();
    await expect(page.getByText("4. LLM Generation")).toBeVisible();
    await expect(page.getByText("5. Claim Verification")).toBeVisible();

    // Verify RAG Quality Signals
    await expect(page.getByText("RAG Quality Telemetry")).toBeVisible();
    await expect(page.getByText("Citation Validity Rate")).toBeVisible();
    await expect(page.getByText("Supported Claim Ratio")).toBeVisible();

    // Verify Retrieval Strategy Breakdown
    await expect(page.getByText("Retrieval Strategy Breakdown")).toBeVisible();

    // Verify Request Trace Inspector Table
    await expect(page.getByText("Operational Request Trace Ring Buffer")).toBeVisible();
  });

  test("filters request traces and inspects trace details in drawer", async ({ page }) => {
    // Force demo mode for deterministic trace inspection
    await page.goto("/observability");
    const demoButton = page.getByRole("button", { name: /View Demo Benchmark|Exit Demo Data/i });
    if (await demoButton.isVisible()) {
      const buttonText = await demoButton.innerText();
      if (buttonText.includes("View Demo Benchmark")) {
        await demoButton.click();
      }
    }

    // Check trace row is visible
    const traceRow = page.locator("tr", { hasText: "req-trace-demo-001" });
    await expect(traceRow).toBeVisible();

    // Filter traces
    const searchInput = page.getByPlaceholder("Search by Request ID or route...");
    await searchInput.fill("req-trace-demo-003");
    await expect(page.locator("tr", { hasText: "req-trace-demo-003" })).toBeVisible();
    await expect(page.locator("tr", { hasText: "req-trace-demo-001" })).not.toBeVisible();

    // Clear filter
    await searchInput.clear();
    await expect(page.locator("tr", { hasText: "req-trace-demo-001" })).toBeVisible();

    // Inspect trace in drawer
    await page.locator("tr", { hasText: "req-trace-demo-001" }).click();
    await expect(page.getByText("Request Trace Inspector")).toBeVisible();
    await expect(page.getByText("X-Request-ID (ContextVar)")).toBeVisible();
    await expect(page.getByText("Pipeline Stage Breakdown")).toBeVisible();
    await expect(page.getByText("Raw Trace JSON")).toBeVisible();

    // Close drawer
    await page.getByLabel("Close panel").click();
    await expect(page.getByText("Request Trace Inspector")).not.toBeVisible();
  });
});

