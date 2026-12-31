import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`slow reply keeps the Gemma warning visible while scrolled at ${width}px`, async ({
    page,
    request,
  }) => {
    const backend = "http://localhost:8100";
    let scenarioId: number | undefined;
    let attemptId: number | undefined;
    let degraded = false;
    let release = () => {};
    const waiting = new Promise<void>((resolve) => {
      release = resolve;
    });
    try {
      const created = await request.post(`${backend}/scenarios`, {
        data: {
          title: "Temporary slow reply check",
          kind: "JOB_TERMS",
          counterpart: "Fictional manager",
          difficulty: "EASY",
          items: [
            {
              name: "Salary",
              unit: "CURRENCY",
              direction: "MORE",
              start_value: 18000,
              target_value: 21000,
              walk_away_value: 19000,
            },
          ],
        },
      });
      expect(created.status()).toBe(201);
      scenarioId = (await created.json()).id;
      const started = await request.post(
        `${backend}/scenarios/${scenarioId}/attempts`,
      );
      expect(started.status()).toBe(201);
      attemptId = (await started.json()).id;
      await page.setViewportSize({ width, height: 900 });
      await page.route("**/api/health", (route) =>
        route.fulfill({
          json: {
            status: "ok",
            ai_service: {
              available: true,
              model: "google:test",
              reason: degraded ? "local_fallback" : "ok",
            },
          },
        }),
      );
      await page.route(`**/api/attempts/${attemptId}/rounds`, async (route) => {
        degraded = true;
        await waiting;
        await route.fulfill({
          status: 503,
          json: { detail: "AI service unavailable" },
        });
      });
      await page.goto(`/attempt/${attemptId}`);
      await page
        .getByLabel("Your reply to Fictional manager…")
        .fill("Synthetic message for the isolated pending-reply check.");
      await page.getByRole("button", { name: "Send", exact: true }).click();
      await expect(page.locator(".pending-reply")).toContainText(
        "still being processed",
        { timeout: 12000 },
      );
      await page.locator(".pending-reply").scrollIntoViewIfNeeded();
      const banner = page.locator(".service-load");
      await expect(banner).toContainText("Gemma");
      const rect = await banner.boundingBox();
      expect(rect!.y).toBeGreaterThanOrEqual(0);
      expect(rect!.y + rect!.height).toBeLessThanOrEqual(900);
      await expect(
        page.getByRole("button", { name: "Sending…" }),
      ).toBeDisabled();
      await page.screenshot({
        path: `/private/tmp/agora-pending-reply-${width}.png`,
        fullPage: false,
      });
      degraded = false;
      release();
      await expect(page.getByLabel("Your unsent message")).toHaveValue(
        "Synthetic message for the isolated pending-reply check.",
      );
      await expect(page.locator(".pending-reply")).toHaveCount(0);
      await expect(banner).toHaveCount(0);
      expect(
        (await (await request.get(`${backend}/attempts/${attemptId}`)).json())
          .rounds_used,
      ).toBe(0);
    } finally {
      release();
      if (attemptId) {
        expect(
          (await request.delete(`${backend}/attempts/${attemptId}`)).status(),
        ).toBe(204);
        console.log(`Deleted pending-reply test attempt ${attemptId}.`);
      }
      if (scenarioId) {
        expect(
          (await request.delete(`${backend}/scenarios/${scenarioId}`)).status(),
        ).toBe(204);
        console.log(`Deleted pending-reply test scenario ${scenarioId}.`);
      }
    }
  });
}
