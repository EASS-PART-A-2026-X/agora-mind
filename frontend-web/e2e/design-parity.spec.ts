import { test, expect, type Page } from "@playwright/test";
async function reference(page: Page, width: number) {
  await page.setViewportSize({ width, height: 1000 });
  await page.goto("http://localhost:8601");
  await page
    .getByRole("button", { name: "Start practising", exact: true })
    .waitFor({ timeout: 60000 });
  await page.evaluate(() => document.fonts.ready);
  await page
    .locator(".hero-athena")
    .evaluate((e: HTMLImageElement) => e.decode());
}
async function web(page: Page, width: number) {
  await page.setViewportSize({ width, height: 1000 });
  await page.goto("/");
  await page
    .getByRole("link", { name: "Practise this", exact: true })
    .first()
    .waitFor();
  await page.evaluate(() => document.fonts.ready);
  await page.locator(".hero img").evaluate((e: HTMLImageElement) => e.decode());
}
for (const width of [1440, 390])
  test(`home design keeps the reference rhythm at ${width}px`, async ({
    page,
    context,
  }) => {
    const old = await context.newPage();
    await reference(old, width);
    await web(page, width);
    // React uses a wider frame than the Streamlit reference on purpose, so
    // only the vertical rhythm has to match. The hero's actions are left out:
    // the wider text column wraps the sentence above them differently.
    const pairs = [
      [".st-key-top-nav", "header"],
      [".brand-wordmark", ".brand"],
      [".st-key-overview-header", ".hero"],
      [".hero-title", ".hero h1"],
      [".hero-athena", ".hero img"],
      ["h2", ".practice-heading"],
      [".st-key-practice-1", ".marble"],
    ];
    for (const [a, b] of pairs) {
      const r = await old.locator(a).first().boundingBox();
      const n = await page.locator(b).first().boundingBox();
      for (const key of ["y", "height"] as const)
        expect(Math.abs(r![key] - n![key]), `${a}/${b} ${key}`).toBeLessThan(1);
    }
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    expect(
      await old
        .locator(".brand-wordmark")
        .evaluate((e) => getComputedStyle(e).font),
    ).toBe(
      await page.locator(".brand").evaluate((e) => getComputedStyle(e).font),
    );
    await expect(
      page.getByRole("button", { name: /light|dark|profile/i }),
    ).toHaveCount(0);
    await expect(page.locator("footer")).toHaveCount(0);
    await expect(page.locator(".brand")).toHaveJSProperty("tagName", "SPAN");
    await expect(page.locator(".marble")).toHaveCount(3);
    await expect(
      page.getByText("Ask for a raise", { exact: true }),
    ).toBeVisible();
    if (width === 390) {
      await expect(page.locator(".desktop-nav")).toBeHidden();
      await page
        .getByRole("button", { name: "Navigation", exact: true })
        .click();
      await page
        .getByRole("link", { name: "My negotiations", exact: true })
        .last()
        .click();
      await expect(
        page.getByRole("heading", { name: "My negotiations", exact: true }),
      ).toBeVisible();
      await expect(page.locator(".mobile-navigation nav")).toHaveCount(0);
      await page.goto("/");
      await page
        .getByRole("link", { name: "Practise this", exact: true })
        .first()
        .waitFor();
    }
    await page.screenshot({
      path: `test-results/design/react-home-${width}.png`,
      fullPage: true,
    });
    await old.screenshot({
      path: `test-results/design/reference-home-${width}.png`,
      fullPage: true,
    });
    await old.close();
  });
test("compact setup and room keep HEAD information hierarchy", async ({
  page,
  request,
}) => {
  let sid: number | undefined;
  try {
    await page.goto("/new?example=2");
    await expect(page.getByText("Your goal", { exact: true })).toBeVisible();
    for (const label of [
      "Date and time",
      "Their role",
      "Traits (separate with commas)",
      "Context",
      "Difficulty",
    ])
      await expect(page.getByLabel(label, { exact: true })).toHaveCount(0);
    await expect(
      page.getByRole("columnheader", { name: "Walk-away", exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: "test-results/design/react-review-1440.png",
      fullPage: true,
    });
    const created = page.waitForResponse(
      (r) =>
        r.url().endsWith("/api/scenarios") && r.request().method() === "POST",
    );
    await page
      .getByRole("button", { name: "Create and start practising", exact: true })
      .click();
    const scenario = await (await created).json();
    sid = scenario.id;
    await expect(
      page.getByRole("heading", { name: "Before you start", exact: true }),
    ).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page
      .getByRole("button", { name: "Back to the room", exact: true })
      .click();
    await expect(
      page.getByRole("button", { name: "Continue practice", exact: true }),
    ).toHaveCount(0);
    await expect(page.getByText("No date yet", { exact: false })).toHaveCount(
      0,
    );
    await expect(page.locator(".room-heading img")).toHaveCount(0);
    await expect(page.locator(".preparation h2").first()).toHaveText(
      "Your numbers",
    );
    await expect(page.locator(".prepare-points summary")).toHaveText(
      "Prepare your talking points",
    );
    await page.screenshot({
      path: "test-results/design/react-room-1440.png",
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Start practice chat", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Enter practice chat", exact: true })
      .click();
    await expect(page.locator(".dialogue h1")).toHaveText(scenario.title);
    await expect(page.locator("main>h1")).toHaveCount(0);
    await page.screenshot({
      path: "test-results/design/react-practice-1440.png",
      fullPage: true,
    });
    await expect(
      page.getByRole("button", { name: "Walk away", exact: true }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: "Accept this offer", exact: true }),
    ).toHaveCount(0);
    await page
      .getByRole("button", { name: "Ask for their range", exact: true })
      .click();
    await expect(
      page.getByRole("textbox", {
        name: `Your reply to ${scenario.counterpart}…`,
        exact: true,
      }),
    ).toHaveValue("Before we go further, what range do you have in mind?");
    const sent = page.waitForResponse(
      (r) => /\/rounds$/.test(r.url()) && r.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Send", exact: true }).click();
    expect((await sent).status()).toBe(201);
    await page.getByRole("button", { name: "Walk away", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Terms at a glance", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("Revealed: where their line was", { exact: true }),
    ).toHaveCount(0);
    await page.screenshot({
      path: "test-results/design/react-outcome-1440.png",
      fullPage: true,
    });
  } finally {
    if (sid) {
      const tries = await (
        await request.get(
          `http://localhost:8100/attempts?scenario_id=${sid}&limit=100`,
        )
      ).json();
      for (const t of tries.reverse())
        expect(
          (await request.delete(`http://localhost:8100/attempts/${t.id}`)).ok(),
        ).toBeTruthy();
      expect(
        (await request.delete(`http://localhost:8100/scenarios/${sid}`)).ok(),
      ).toBeTruthy();
      console.log(`Deleted design test scenario ${sid}.`);
    }
    await request.delete("http://localhost:8100/draft");
  }
});
