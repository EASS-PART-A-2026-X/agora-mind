import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`guided Easy conversation and load notice at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 1000 });
    let model = "google:gemini-2.5-flash";
    await page.route("**/api/health", (route) =>
      route.fulfill({
        json: {
          status: "ok",
          ai_service: {
            available: true,
            model,
            reason: model.startsWith("ollama:") ? "local_fallback" : "ok",
          },
        },
      }),
    );
    await page.goto("/how");
    await expect(
      page.getByRole("heading", { name: "How it works", exact: true }),
    ).toBeVisible();
    await expect(page.getByText("The servers are busy.")).toHaveCount(0);
    model = "ollama:gemma3:4b";
    await expect(page.getByRole("status")).toContainText("may take longer", {
      timeout: 8000,
    });
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByText("Alex · Your manager")).toBeVisible();
    await expect(page.getByText(/I’d like to discuss/)).toBeVisible();
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByText(/Over the last quarter/)).toBeVisible();
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByText(/I can also document/)).toBeVisible();
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByText("Above your floor of 19,500")).toBeVisible();
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByText("Your coach", { exact: true })).toBeVisible();
    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    model = "groq:llama-3.3-70b-versatile";
    await expect(page.getByText("The servers are busy.")).toHaveCount(0, {
      timeout: 8000,
    });
    await page.screenshot({
      path: `/private/tmp/agora-how-feedback-${width}.png`,
      fullPage: true,
    });
    await page.getByRole("button", { name: "Play walkthrough" }).click();
    await expect(
      page.getByRole("heading", { name: "Know what you’re asking for" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Pause walkthrough" }).click();
    await page.screenshot({
      path: `/private/tmp/agora-how-prepare-${width}.png`,
      fullPage: true,
    });
  });
}
