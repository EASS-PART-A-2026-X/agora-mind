import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`recorded walkthrough and explanation at ${width}px`, async ({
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
    const writes: string[] = [];
    page.on("request", (request) => {
      if (request.method() !== "GET" && request.url().includes("/api/"))
        writes.push(request.url());
    });
    await page.goto("/how");
    await expect(
      page.getByRole("heading", { name: "How it works", exact: true }),
    ).toBeVisible();
    const video = page.locator("video");
    await expect(video).toBeVisible();
    await expect(video).toHaveJSProperty("paused", true);
    await expect
      .poll(() => video.evaluate((el: HTMLVideoElement) => el.readyState))
      .toBeGreaterThanOrEqual(1);
    expect(
      await video.evaluate((el: HTMLVideoElement) => el.duration),
    ).toBeGreaterThan(60);
    await expect(page.locator("audio")).toHaveCount(0);
    for (const name of [
      "Make it yours",
      "Practise with purpose",
      "Try a better approach",
    ]) {
      await expect(
        page.getByRole("heading", { name, exact: true }),
      ).toBeVisible();
    }
    await page.getByText("What you’ll see in the video").click();
    await expect(
      page.getByText(/all your negotiations live here/),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    model = "ollama:gemma3:4b";
    await expect(page.getByRole("status")).toContainText("may take longer", {
      timeout: 8000,
    });
    model = "google:gemini-2.5-flash";
    await expect(page.getByText("The servers are busy.")).toHaveCount(0, {
      timeout: 8000,
    });
    expect(writes).toEqual([]);
    await page.screenshot({
      path: `/private/tmp/agora-how-video-${width}.png`,
      fullPage: true,
    });
  });
}
