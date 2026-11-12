import { test, expect } from "@playwright/test";

test.describe("TEST 29 & 30: Theme Persistence & Responsive Layouts", () => {
  test("TEST 29: theme toggle alternates between dark and light modes and persists", async ({ page }) => {
    await page.goto("/");

    // Locate theme toggle button in TopNav
    const themeBtn = page.getByRole("button", { name: /Switch to (light|dark) mode|Toggle theme/i });
    await expect(themeBtn).toBeVisible();

    const html = page.locator("html");
    const initialIsDark = await html.evaluate((el) => el.classList.contains("dark"));

    // Toggle theme
    await themeBtn.click();
    const afterToggleIsDark = await html.evaluate((el) => el.classList.contains("dark"));
    expect(afterToggleIsDark).toBe(!initialIsDark);

    // Refresh page to verify persistence
    await page.reload();
    const afterReloadIsDark = await html.evaluate((el) => el.classList.contains("dark"));
    expect(afterReloadIsDark).toBe(afterToggleIsDark);
  });

  const viewports = [
    { name: "Desktop Large", width: 1440, height: 900 },
    { name: "Desktop Standard", width: 1280, height: 800 },
    { name: "Tablet Landscape", width: 1024, height: 768 },
    { name: "Tablet Portrait", width: 768, height: 1024 },
    { name: "Mobile Phone", width: 390, height: 844 },
  ];

  for (const vp of viewports) {
    test(`TEST 30: layout adapts gracefully at ${vp.name} (${vp.width}x${vp.height}) without horizontal overflow`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto("/");

      // Verify no horizontal overflow beyond viewport width
      const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(scrollWidth).toBeLessThanOrEqual(vp.width + 5);

      if (vp.width < 768) {
        // Mobile menu toggle button should be present
        const mobileMenuBtn = page.getByRole("button", { name: /Toggle menu/i });
        await expect(mobileMenuBtn).toBeVisible();
      }
    });
  }
});
