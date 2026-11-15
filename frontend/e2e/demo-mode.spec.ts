import { test, expect } from "@playwright/test";

test.describe("TEST 03, 14, 15, 17, 18, 32: Demo Mode & Grounded Verification", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/assistant?demo=true");
    await expect(page.getByText("Demo Mode: Active")).toBeVisible();
  });

  test("TEST 03 & 14: executes demo question and renders grounded answer", async ({ page }) => {
    await page.getByText("Data Retention Period").click();
    await expect(page.getByText("Under Northstar Technologies' Data Retention Policy")).toBeVisible({ timeout: 15000 });
    // Sources list shows retrieved document references
    await expect(page.getByText("Inspect 2 Sources")).toBeVisible();
  });

  test("TEST 15 & 32: opens evidence drawer with chunk excerpt and entailment status", async ({ page }) => {
    await page.getByText("Data Retention Period").click();
    await expect(page.getByText("Under Northstar Technologies' Data Retention Policy")).toBeVisible({ timeout: 15000 });

    const citation = page.getByTitle("Inspect citation source [1]").first();
    await citation.click();

    await expect(page.getByText("Citation & Evidence Inspector")).toBeVisible();
    await expect(page.getByText("CLAIM ENTAILMENT")).toBeVisible();
    await expect(page.getByText("SOURCE METADATA")).toBeVisible();
    await expect(page.getByText("Chunk #0")).toBeVisible();
  });

  test("TEST 17: displays grounded refusal on questions without evidence", async ({ page }) => {
    await page.getByText("Grounding Refusal (Zero Hallucination)").click();
    await expect(page.getByText("Insufficient Evidence for Grounded Answer")).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/I cannot answer this question based on the available knowledge base/i)).toBeVisible();
  });

  test("TEST 18: displays contradiction alert banner when policy conflict is detected", async ({ page }) => {
    await page.getByText("Contradiction Detection (Policy Conflict)").click();
    await expect(page.getByText("Conflicting Evidence Detected")).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/Direct temporal conflict between legacy 2025 guidelines/i)).toBeVisible();
  });
});

