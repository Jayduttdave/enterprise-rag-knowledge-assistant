import { test, expect } from "@playwright/test";

test.describe("TEST 31, 33, 36, 37: Advanced UI Interactions & Input Resiliency", () => {
  test("TEST 31: command palette opens via keyboard shortcut and navigates", async ({ page }) => {
    await page.goto("/");

    // Press Ctrl+K or Cmd+K
    await page.keyboard.press("Control+k");
    await expect(page.getByPlaceholder("Type a command or search destination...")).toBeVisible();

    // Type search
    await page.keyboard.type("Settings");
    await page.keyboard.press("Enter");

    // Expect navigation to settings
    await expect(page).toHaveURL(/.*\/settings/);
    await expect(page.getByRole("heading", { name: "System Configuration & Engine Settings" })).toBeVisible();
  });

  test("TEST 33: refreshing assistant in demo mode restores state without hydration crash", async ({ page }) => {
    await page.goto("/assistant?demo=true");
    await expect(page.getByText("Demo Mode: Active")).toBeVisible();

    // Reload page
    await page.reload();
    await expect(page.getByText("Demo Mode: Active")).toBeVisible();
    await expect(page.getByText("Grounded Knowledge Assistant")).toBeVisible();
  });

  test("TEST 37: long question input bounds gracefully without layout distortion", async ({ page }) => {
    await page.goto("/assistant");
    const textarea = page.getByPlaceholder("Ask a question about data retention, security policies, incident SLA...");
    await expect(textarea).toBeVisible();

    const longText = "What is the policy regarding database query logs? ".repeat(20);
    await textarea.fill(longText);

    // Verify textarea expands up to max-height without horizontal page scroll
    const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    const clientWidth = await page.evaluate(() => document.documentElement.clientWidth);
    expect(scrollWidth).toBeLessThanOrEqual(clientWidth + 5);
  });
});

