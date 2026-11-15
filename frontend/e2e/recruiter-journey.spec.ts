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
    await expect(page.getByRole("heading", { name: "Enterprise RAG Knowledge Assistant" })).toBeVisible();
    await expect(page.getByText("Multi-Stage Hybrid Retrieval & Grounded Verification Engine")).toBeVisible();

    // Verify 7-stage interactive RAG pipeline visualizer
    await expect(page.getByText("End-to-End Pipeline Architecture")).toBeVisible();
    await expect(page.getByText("1. Ingestion")).toBeVisible();
    await expect(page.getByText("4. RRF Fusion")).toBeVisible();
    await expect(page.getByText("7. Verification")).toBeVisible();

    // 2. Click Explore Interactive Demo
    const exploreBtn = page.getByRole("link", { name: "Explore Interactive Demo" });
    await expect(exploreBtn).toBeVisible();
    await exploreBtn.click();

    // 3. Arrive at Assistant in Demo Mode
    await expect(page).toHaveURL(/.*\/assistant\?demo=true/);
    await expect(page.getByText("Grounded Knowledge Assistant")).toBeVisible();
    await expect(page.getByText("Demo Mode: Active")).toBeVisible();

    // 4. Click a suggested question: "Data Retention Period"
    const retentionBtn = page.getByText("Data Retention Period");
    await expect(retentionBtn).toBeVisible();
    await retentionBtn.click();

    // 5. Verify User query and Grounded Assistant Answer
    await expect(page.getByText("What is the company's data retention period")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("Under Northstar Technologies' Data Retention Policy")).toBeVisible({ timeout: 15000 });

    // 6. Verify Interactive Citation Badges [1], [2]
    const citation1 = page.getByTitle("Inspect citation source [1]").first();
    await expect(citation1).toBeVisible();
    await citation1.click();

    // 7. Verify Citation & Evidence Inspector side drawer opens
    await expect(page.getByText("Citation & Evidence Inspector")).toBeVisible();
    await expect(page.getByText("CLAIM ENTAILMENT")).toBeVisible();
    await expect(page.getByText("SOURCE METADATA")).toBeVisible();
    await expect(page.getByText("Northstar_Data_Retention_Policy_v3.pdf")).toBeVisible();

    // Close drawer
    const closeDrawerBtn = page.getByRole("button", { name: "Close drawer" });
    if (await closeDrawerBtn.isVisible()) {
      await closeDrawerBtn.click();
    }

    // 8. Navigate to Search Lab
    await page.getByRole("link", { name: "Search Lab" }).click();
    await expect(page).toHaveURL(/.*\/search/);
    await expect(page.getByRole("heading", { name: "Retrieval Laboratory" })).toBeVisible();

    // Toggle 4-Way Comparison Mode
    const compareToggle = page.getByText("4-Way Comparison");
    await compareToggle.click();
    await expect(page.getByText("1. Dense Vector (Cosine)")).toBeVisible();
    await expect(page.getByText("2. Sparse Lexical (tsvector)")).toBeVisible();
    await expect(page.getByText("3. Hybrid RRF Fusion")).toBeVisible();
    await expect(page.getByText("4. Cross-Encoder Reranked")).toBeVisible();

    // 9. Navigate to Evaluation Dashboard
    await page.getByRole("link", { name: "Evaluation" }).click();
    await expect(page).toHaveURL(/.*\/evaluation/);
    await expect(page.getByRole("heading", { name: "RAG Evaluation & Quality Benchmarks" })).toBeVisible();

    // Verify benchmark KPIs
    await expect(page.getByText("NDCG@5 (Ranking Quality)")).toBeVisible();
    await expect(page.getByText("Mean Reciprocal Rank (MRR)")).toBeVisible();
    await expect(page.getByText("Hit Rate @ 5")).toBeVisible();

    // Verify 4-strategy ablation matrix table
    await expect(page.getByText("Retrieval Strategy Ablation Matrix")).toBeVisible();
    await expect(page.getByText("Automated CI Regression Quality Gates")).toBeVisible();

    // 10. Confirm zero fatal console errors
    const fatalErrors = consoleErrors.filter((e) => !e.includes("favicon") && !e.includes("hydration"));
    expect(fatalErrors.length).toBe(0);
  });
});

