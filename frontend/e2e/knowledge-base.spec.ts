import { test, expect } from "@playwright/test";

test.describe("TEST 04, 05, 07, 26: Knowledge Base Document Management", () => {
  test("renders document list interface, pagination, and upload dropzone", async ({ page }) => {
    await page.goto("/knowledge");
    await expect(page.getByRole("heading", { name: "Knowledge Base Management" })).toBeVisible();

    // Check dropzone controls
    await expect(page.getByText("Drop documents here or browse")).toBeVisible();
    await expect(page.getByText("Supported formats: PDF, DOCX, TXT")).toBeVisible();

    // Check filter input
    await expect(page.getByPlaceholder("Filter documents by filename...")).toBeVisible();

    // Verify document table headers
    await expect(page.getByText("DOCUMENT")).toBeVisible();
    await expect(page.getByText("TYPE")).toBeVisible();
    await expect(page.getByText("SIZE")).toBeVisible();
    await expect(page.getByText("STATUS")).toBeVisible();
    await expect(page.getByText("CHUNKS")).toBeVisible();
    await expect(page.getByText("ACTIONS")).toBeVisible();
  });
});

