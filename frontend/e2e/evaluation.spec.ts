import { test, expect } from "@playwright/test";

test.describe("TEST 27 & 28: Evaluation Dashboard & Ablation Matrix", () => {
  test("renders benchmark KPIs, 4-strategy ablation matrix, and CI quality gates", async ({ page }) => {
    await page.goto("/evaluation");
    await expect(page.getByRole("heading", { name: "RAG Evaluation & Quality Benchmarks" })).toBeVisible();

    // Summary Metric Cards
    await expect(page.getByText("NDCG@5 (Ranking Quality)")).toBeVisible();
    await expect(page.getByText("Mean Reciprocal Rank (MRR)")).toBeVisible();
    await expect(page.getByText("Hit Rate @ 5")).toBeVisible();
    await expect(page.getByText("Faithfulness (Zero Hallucination)")).toBeVisible();

    // Ablation Matrix Table with 4 strategies
    await expect(page.getByText("Retrieval Strategy Ablation Matrix")).toBeVisible();
    await expect(page.getByText("1. Sparse Lexical (tsvector)")).toBeVisible();
    await expect(page.getByText("2. Dense Vector (pgvector)")).toBeVisible();
    await expect(page.getByText("3. Hybrid (RRF k=60)")).toBeVisible();
    await expect(page.getByText("4. Hybrid + Cross-Encoder")).toBeVisible();

    // Verify CI quality gates section
    await expect(page.getByText("Automated CI Regression Quality Gates")).toBeVisible();
    const passedGates = page.locator("span:has-text('PASSED')");
    expect(await passedGates.count()).toBeGreaterThanOrEqual(3);
  });
});

