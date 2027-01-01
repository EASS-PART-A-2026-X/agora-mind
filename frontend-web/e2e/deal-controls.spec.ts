import { expect, test } from "@playwright/test";

const backend = "http://localhost:8100";
for (const width of [1440, 390]) {
  test(`accept the first offer beside the reply box at ${width}px`, async ({
    page,
    request,
  }) => {
    let sid: number | undefined;
    let aid: number | undefined;
    try {
      const response = await request.post(`${backend}/scenarios`, {
        data: {
          title: `E2E nearby deal ${width}`,
          kind: "JOB_TERMS",
          counterpart: "Test manager",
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
      expect(response.status()).toBe(201);
      sid = (await response.json()).id;
      const started = await request.post(
        `${backend}/scenarios/${sid}/attempts`,
      );
      expect(started.status()).toBe(201);
      aid = (await started.json()).id;
      await page.setViewportSize({ width, height: 900 });
      await page.goto(`/attempt/${aid}`);
      const composer = page.locator(".composer");
      const accept = composer.getByRole("button", {
        name: "Accept this offer",
        exact: true,
      });
      await expect(accept).toHaveCount(0);
      await page
        .getByLabel("Your reply to Test manager…", { exact: true })
        .fill(
          "Could we discuss my salary and the responsibilities I have taken on?",
        );
      const reply = page.waitForResponse(
        (r) =>
          r.url().endsWith(`/attempts/${aid}/rounds`) &&
          r.request().method() === "POST",
      );
      await page.getByRole("button", { name: "Send", exact: true }).click();
      const result = await reply;
      expect(result.status(), await result.text()).toBe(201);
      await expect(accept).toBeEnabled();
      const latest = (
        await (await request.get(`${backend}/attempts/${aid}`)).json()
      ).rounds[0].counterpart_offer;
      // Round 1's starting-value offer must be acceptable too.
      expect(latest[0].value).toBe(18000);
      await page
        .getByLabel("Your reply to Test manager…", { exact: true })
        .scrollIntoViewIfNeeded();
      await accept.scrollIntoViewIfNeeded();
      const field = await composer.locator("textarea").boundingBox();
      const control = await accept.boundingBox();
      expect(Math.abs(control!.y - (field!.y + field!.height))).toBeLessThan(
        180,
      );
      expect(control!.y + control!.height).toBeLessThanOrEqual(900);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: `test-results/agora-nearby-deal-${width}.png`,
        fullPage: true,
      });
      // A pending send prevents racing it with a close. A rejected send restores both controls.
      let finish!: () => void;
      const gate = new Promise<void>((resolve) => {
        finish = resolve;
      });
      await page.route(`**/api/attempts/${aid}/rounds`, async (route) => {
        await gate;
        await route.fulfill({
          status: 503,
          json: { detail: "AI service unavailable" },
        });
      });
      await page
        .getByLabel("Your reply to Test manager…", { exact: true })
        .fill("I also improved the team's onboarding process.");
      await page.getByRole("button", { name: "Send", exact: true }).click();
      await expect(accept).toBeDisabled();
      await expect(
        composer.getByRole("button", { name: "Walk away", exact: true }),
      ).toBeDisabled();
      finish();
      await expect(page.getByLabel("Your unsent message")).toHaveValue(
        "I also improved the team's onboarding process.",
      );
      await expect(accept).toBeEnabled();
      await accept.click();
      await expect(
        page.getByRole("heading", { name: /^You closed at/ }),
      ).toBeVisible();
      const closed = await (
        await request.get(`${backend}/attempts/${aid}`)
      ).json();
      expect(closed.status).toBe("DEAL");
      expect(closed.rounds_used).toBe(1);
      const outcome = await (
        await request.get(`${backend}/attempts/${aid}/outcome`)
      ).json();
      expect(outcome[0].agreed).toBe(latest[0].value);
      await page
        .getByRole("link", { name: "Back to the conversation", exact: true })
        .click();
      await expect(
        page.getByRole("button", { name: "Accept this offer", exact: true }),
      ).toHaveCount(0);
    } finally {
      if (aid)
        expect(
          (await request.delete(`${backend}/attempts/${aid}`)).status(),
        ).toBe(204);
      if (sid) {
        expect(
          (await request.delete(`${backend}/scenarios/${sid}`)).status(),
        ).toBe(204);
        console.log(`Deleted deal-controls test scenario ${sid} and its try.`);
      }
    }
  });
}
