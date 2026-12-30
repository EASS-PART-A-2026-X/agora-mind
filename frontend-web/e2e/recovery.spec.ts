import { test, expect } from "@playwright/test";

const backend = "http://localhost:8100";
let scenarioId: number | undefined;
let attemptId: number | undefined;

test.beforeEach(async ({ request }) => {
  const scenario = await request.post(`${backend}/scenarios`, {
    data: {
      title: "Temporary read failure rehearsal",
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
  expect(scenario.status()).toBe(201);
  scenarioId = (await scenario.json()).id;
  const attempt = await request.post(
    `${backend}/scenarios/${scenarioId}/attempts`,
  );
  expect(attempt.status()).toBe(201);
  attemptId = (await attempt.json()).id;
});

test.afterEach(async ({ request }) => {
  try {
    if (attemptId) {
      expect(
        (await request.delete(`${backend}/attempts/${attemptId}`)).status(),
      ).toBe(204);
      console.log(`Deleted recovery test attempt ${attemptId}.`);
    }
  } finally {
    attemptId = undefined;
    if (scenarioId) {
      expect(
        (await request.delete(`${backend}/scenarios/${scenarioId}`)).status(),
      ).toBe(204);
      console.log(`Deleted recovery test scenario ${scenarioId}.`);
    }
    scenarioId = undefined;
  }
});

test("a failed initial read can be reloaded without starting or sending another try", async ({
  page,
  request,
}) => {
  let failing = true;
  let sends = 0;
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/rounds")) sends++;
  });
  await page.route(`**/api/attempts/${attemptId}`, (route) =>
    failing
      ? route.fulfill({
          status: 504,
          contentType: "application/json",
          body: '{"detail":"The server is waking up or unavailable. Wait, then reload."}',
        })
      : route.continue(),
  );
  await page.goto(`/attempt/${attemptId}`);
  await expect(page.getByRole("alert")).toContainText("unavailable");
  await expect(
    page.getByRole("button", { name: "Reload conversation", exact: true }),
  ).toBeVisible();
  failing = false;
  await page
    .getByRole("button", { name: "Reload conversation", exact: true })
    .click();
  await expect(
    page.getByLabel("Your reply to Fictional manager…"),
  ).toBeVisible();
  expect(sends).toBe(0);
  expect(
    (await (await request.get(`${backend}/attempts/${attemptId}`)).json())
      .rounds_used,
  ).toBe(0);
});

for (const [device, width, height] of [
  ["desktop", 1440, 1000],
  ["mobile", 390, 844],
] as const) {
  test(`${device}: a failed background read keeps the conversation and unsent reply`, async ({
    page,
    request,
  }) => {
    await page.setViewportSize({ width, height });
    await page.goto(`/attempt/${attemptId}`);
    const reply = page.getByLabel("Your reply to Fictional manager…");
    await reply.fill("Keep this unsent reply during the connection failure.");
    let failing = true;
    let sends = 0;
    page.on("request", (r) => {
      if (r.method() === "POST" && r.url().endsWith("/rounds")) sends++;
    });
    await page.route(`**/api/attempts/${attemptId}`, (route) =>
      failing
        ? route.fulfill({
            status: 504,
            contentType: "application/json",
            body: '{"detail":"The server is waking up or unavailable. Wait, then reload."}',
          })
        : route.continue(),
    );
    const failedRead = page.waitForResponse(
      (r) =>
        r.url().endsWith(`/api/attempts/${attemptId}`) && r.status() === 504,
    );
    await page.evaluate(() =>
      window.dispatchEvent(new Event("visibilitychange")),
    );
    await failedRead;
    await expect(page.getByRole("alert")).toContainText(
      "last loaded conversation is still shown",
    );
    await expect(reply).toHaveValue(
      "Keep this unsent reply during the connection failure.",
    );
    await page.screenshot({
      path: `test-results/read-recovery-${device}.png`,
      fullPage: true,
    });
    failing = false;
    await page
      .getByRole("button", { name: "Reload conversation", exact: true })
      .click();
    await expect(page.getByRole("alert")).toHaveCount(0);
    await expect(reply).toHaveValue(
      "Keep this unsent reply during the connection failure.",
    );
    expect(sends).toBe(0);
    expect(
      (await (await request.get(`${backend}/attempts/${attemptId}`)).json())
        .rounds_used,
    ).toBe(0);
  });
}
