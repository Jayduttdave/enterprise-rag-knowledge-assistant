import { test, expect } from "@playwright/test";

test.describe("TEST 08-13: Search Lab & Multi-Strategy Retrieval", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/search");
  });

  test("TEST 08-11: selects each retrieval strategy without errors", async ({ page }) => {
    await expect(page.getByRole("heading", { name: "Retrieval Engineering Lab" })).toBeVisible();

    // Verify strategy buttons
    const vectorBtn = page.getByRole("button", { name: "vector", exact: true });
    const lexicalBtn = page.getByRole("button", { name: "lexical", exact: true });
    const hybridBtn = page.getByRole("button", { name: "hybrid", exact: true });
    const rerankedBtn = page.getByRole("button", { name: "reranked", exact: true });

    await expect(vectorBtn).toBeVisible();
    await expect(lexicalBtn).toBeVisible();
    await expect(hybridBtn).toBeVisible();
    await expect(rerankedBtn).toBeVisible();

    // Switch strategies
    await lexicalBtn.click();
    await hybridBtn.click();
    await rerankedBtn.click();
    await vectorBtn.click();
  });

  test("TEST 12: renders 4-way parallel retrieval comparison grid", async ({ page }) => {
    const compareToggle = page.getByRole("button", { name: /Compare All 4 Strategies/i });
    await compareToggle.click();

    // Click sample query to run comparison search
    await page.getByRole("button", { name: "data retention schedule for customer transaction records" }).click();

    // Verify 4 strategy column headers appear
    await expect(page.getByText("1. Dense Vector (pgvector)")).toBeVisible();
    await expect(page.getByText("2. Sparse Lexical (tsvector)")).toBeVisible();
    await expect(page.getByText("3. Hybrid (RRF Fusion)")).toBeVisible();
    await expect(page.getByText("4. Cross-Encoder Reranked")).toBeVisible();
  });
});
