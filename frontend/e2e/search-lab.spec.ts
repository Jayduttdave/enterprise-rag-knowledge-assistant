import { test, expect } from "@playwright/test";

test.describe("TEST 08-13: Search Lab & Multi-Strategy Retrieval", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/search");
  });

  test("TEST 08-11: selects each retrieval strategy without errors", async ({ page }) => {
    await expect(page.getByRole("heading", { name: "Retrieval Laboratory" })).toBeVisible();

    // Verify strategy buttons
    const vectorBtn = page.getByRole("button", { name: "Semantic Vector" });
    const lexicalBtn = page.getByRole("button", { name: "Sparse Lexical" });
    const hybridBtn = page.getByRole("button", { name: "Hybrid (RRF)" });
    const rerankedBtn = page.getByRole("button", { name: "Cross-Encoder" });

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
    const compareToggle = page.getByText("4-Way Comparison");
    await compareToggle.click();

    // Verify 4 strategy column headers appear
    await expect(page.getByText("1. Dense Vector (Cosine)")).toBeVisible();
    await expect(page.getByText("2. Sparse Lexical (tsvector)")).toBeVisible();
    await expect(page.getByText("3. Hybrid RRF Fusion")).toBeVisible();
    await expect(page.getByText("4. Cross-Encoder Reranked")).toBeVisible();
  });
});

