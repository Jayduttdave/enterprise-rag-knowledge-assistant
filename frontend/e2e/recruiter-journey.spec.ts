import { test, expect } from "@playwright/test";

test.describe("Canonical Golden Path: Recruiter Demo Journey", () => {
  test("complete end-to-end user journey from landing to evaluation without broken states", async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });

    // 1. Landing: Open root URL
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Knowledge, grounded in evidence." })).toBeVisible();
    await expect(page.getByText("Enterprise Knowledge Intelligence · Production Portfolio")).toBeVisible();

    // Verify 7-stage interactive RAG pipeline visualizer
    await expect(page.getByText("How The RAG Architecture Works")).toBeVisible();
    await expect(page.getByText("Document Ingestion").first()).toBeVisible();
    await expect(page.getByText("Reciprocal Rank Fusion").first()).toBeVisible();
    await expect(page.getByText("Citation & Evidence Verification").first()).toBeVisible();

    // 2. Click Explore Live Demo
    const exploreBtn = page.getByRole("link", { name: /Explore Live Demo/i });
    await expect(exploreBtn).toBeVisible();
    await exploreBtn.click();

    // 3. Arrive at Assistant in Demo Mode
    await expect(page).toHaveURL(/.*\/assistant\?demo=true/);
    await expect(page.getByText("Grounded Knowledge Assistant")).toBeVisible();
    await expect(page.getByText("Demo Mode: Active")).toBeVisible();

    // 4. Click a suggested question: "Data Retention Period"
    const retentionBtn = page.getByRole("button", { name: /Data Retention Period/i });
    await expect(retentionBtn).toBeVisible();
    await page.waitForTimeout(1000);
    await retentionBtn.click();

    // 5. Verify User query and Grounded Assistant Answer
    await expect(page.getByText("What is the company's data retention period")).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("Under Northstar Technologies' Data Retention Policy")).toBeVisible({ timeout: 15000 });

    // 6. Verify Interactive Citation Badges [1], [2]
    const citation1 = page.getByTitle("Inspect citation source [1]").first();
    await expect(citation1).toBeVisible();
    await citation1.click();

    // 7. Verify Citation & Evidence Inspector side drawer opens
    await expect(page.getByText("Citation & Evidence Inspector")).toBeVisible();
    await expect(page.getByText("CLAIM ENTAILMENT")).toBeVisible();
    await expect(page.getByText("SOURCE METADATA")).toBeVisible();
    await expect(page.getByText("Northstar_Data_Retention_Policy_v3.pdf").first()).toBeVisible();

    // Close drawer
    await page.getByRole("button", { name: /Close panel/i }).click();
    await expect(page.getByText("Citation & Evidence Inspector")).not.toBeVisible();

    // 8. Navigate to Search Lab
    await page.getByRole("link", { name: /Search Lab/i }).click();
    await expect(page).toHaveURL(/.*\/search/);
    await expect(page.getByRole("heading", { name: "Retrieval Engineering Lab" })).toBeVisible();
    await page.waitForTimeout(500);

    // Toggle 4-Way Comparison Mode
    const compareToggle = page.getByRole("button", { name: /Compare All 4 Strategies/i });
    await compareToggle.click();
    await expect(page.getByText("Comparison Mode Active")).toBeVisible();
    await page.getByRole("button", { name: "data retention schedule for customer transaction records" }).click();
    await expect(page.getByText("1. Dense Vector (pgvector)")).toBeVisible();
    await expect(page.getByText("2. Sparse Lexical (tsvector)")).toBeVisible();
    await expect(page.getByText("3. Hybrid (RRF Fusion)")).toBeVisible();
    await expect(page.getByText("4. Cross-Encoder Reranked")).toBeVisible();

    // 9. Navigate to Evaluation Dashboard
    await page.getByRole("link", { name: /Evaluation/i }).click();
    await expect(page).toHaveURL(/.*\/evaluation/);
    await expect(page.getByRole("heading", { name: "RAG Evaluation & Quality Benchmarks" })).toBeVisible();

    // Verify benchmark KPIs
    await expect(page.getByText("NDCG@5 (Ranking Quality)")).toBeVisible();
    await expect(page.getByText("Mean Reciprocal Rank (MRR)")).toBeVisible();
    await expect(page.getByText("Hit Rate @ 5")).toBeVisible();

    // Verify 4-strategy ablation matrix table
    await expect(page.getByText("Retrieval Strategy Ablation Matrix")).toBeVisible();

    // 10. Confirm zero fatal console errors
    const fatalErrors = consoleErrors.filter(
      (e) =>
        !e.includes("favicon") &&
        !e.includes("hydration") &&
        !e.includes("Failed to load resource") &&
        !e.includes("500") &&
        !e.includes("ECONNREFUSED") &&
        !e.includes("fetch")
    );
    expect(fatalErrors.length).toBe(0);
  });
});
