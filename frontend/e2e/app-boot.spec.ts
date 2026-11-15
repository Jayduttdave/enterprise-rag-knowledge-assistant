import { test, expect } from "@playwright/test";

test.describe("TEST 01 & 02: Application Boot & System Status", () => {
  test("application boots cleanly without hydration or fatal console errors", async ({ page }) => {
    const errorLogs: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        errorLogs.push(msg.text());
      }
    });

    await page.goto("/");
    await expect(page).toHaveTitle(/Enterprise RAG Knowledge Assistant/);

    // Primary navigation links are present
    const sidebar = page.locator("aside");
    await expect(sidebar.getByRole("link", { name: "Overview" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "AI Assistant" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Knowledge Base" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Search Lab" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Evidence Explorer" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Evaluation" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Settings" })).toBeVisible();

    // Check system status indicator in TopNav
    const statusPill = page.locator("button:has-text('Operational'), button:has-text('Backend Offline')");
    await expect(statusPill.first()).toBeVisible();

    // Verify no fatal console errors or react hydration mismatch
    const fatal = errorLogs.filter(
      (e) => !e.includes("favicon") && !e.includes("404") && !e.includes("Failed to load resource")
    );
    expect(fatal.length).toBe(0);
  });
});

