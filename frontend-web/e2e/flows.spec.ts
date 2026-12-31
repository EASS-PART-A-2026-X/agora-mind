import {
  test,
  expect,
  type Page,
  type APIRequestContext,
} from "@playwright/test";
import { writeFileSync } from "node:fs";
const BACKEND = "http://localhost:8100";
const created = new Set<number>();
const title = `React E2E ${Date.now()}`;
async function cleanup(request: APIRequestContext) {
  for (const id of created) {
    const list = await (
      await request.get(`${BACKEND}/attempts?scenario_id=${id}&limit=100`)
    ).json();
    for (const t of list.reverse()) {
      const r = await request.delete(`${BACKEND}/attempts/${t.id}`);
      expect(r.ok()).toBeTruthy();
    }
    expect(
      (await request.delete(`${BACKEND}/scenarios/${id}`)).ok(),
    ).toBeTruthy();
    console.log(`Deleted test scenario ${id} and its tries.`);
  }
  created.clear();
  const r = await request.delete(`${BACKEND}/draft`);
  expect([204, 404]).toContain(r.status());
}
test.afterEach(async ({ request }) => {
  await cleanup(request);
});
async function answer(page: Page, text: string) {
  await page
    .getByRole("textbox", { name: "Type your answer…", exact: true })
    .fill(text);
  await page.getByRole("button", { name: "Send answer", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Checking…", exact: true }),
  ).toHaveCount(0);
}
async function make(request: APIRequestContext, name = title) {
  const r = await request.post(`${BACKEND}/scenarios`, {
    data: {
      title: name,
      counterpart: "Fictional manager",
      kind: "JOB_TERMS",
      difficulty: "EASY",
      items: [
        {
          name: "Salary",
          unit: "CURRENCY",
          direction: "MORE",
          start_value: 18000,
          walk_away_value: 19000,
          target_value: 21000,
        },
      ],
    },
  });
  expect(r.status()).toBe(201);
  const s = await r.json();
  created.add(s.id);
  return s;
}
test("guided setup, draft protection, pending edits, Undo, arguments, edit and delete", async ({
  page,
  request,
}) => {
  await page.goto("/new");
  await answer(page, title);
  await answer(page, "Fictional manager");
  await page.getByRole("button", { name: "Job terms", exact: true }).click();
  await page.getByRole("button", { name: "Salary", exact: true }).click();
  await page.getByRole("button", { name: "Money", exact: true }).click();
  await page
    .getByRole("button", {
      name: "Higher is better (like a salary)",
      exact: true,
    })
    .click();
  await answer(page, "18k");
  await answer(page, "17k");
  await expect(page.getByRole("alert")).toContainText("above");
  await answer(page, "21k");
  await answer(page, "19k");
  // A second term, so that one can be removed in the review.
  await page.getByRole("button", { name: "Add another", exact: true }).click();
  await page.getByRole("button", { name: "Days off", exact: true }).click();
  await page.getByRole("button", { name: "Days", exact: true }).click();
  await page
    .getByRole("button", {
      name: "Higher is better (like a salary)",
      exact: true,
    })
    .click();
  await answer(page, "10");
  await answer(page, "15");
  await answer(page, "12");
  await page.getByRole("button", { name: "That's it", exact: true }).click();
  const second = page.getByLabel("Item 2 name", { exact: true });
  await expect(second).toHaveValue("Days off");
  await page.getByRole("link", { name: "Home", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("Leave without saving?");
  await page
    .getByRole("button", { name: "No, keep working", exact: true })
    .click();
  const remove = page.getByRole("button", {
    name: "Remove Days off",
    exact: true,
  });
  await page.getByText("Remove a term", { exact: true }).click();
  await remove.click();
  await expect(second).toHaveCount(0);
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await expect(second).toHaveValue("Days off");
  await remove.click();
  await expect(second).toHaveCount(0);
  await page.getByLabel("Title", { exact: true }).fill(title + " edited");
  const createdResponse = page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/scenarios") && r.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Create and start practising" })
    .click();
  const s = await (await createdResponse).json();
  created.add(s.id);
  expect(s.title).toBe(title + " edited");
  await expect(page).toHaveURL(new RegExp(`/scenario/${s.id}`));
  expect(s.items).toHaveLength(1);
  await page
    .getByRole("button", { name: "Back to the room", exact: true })
    .click();
  await page.getByText("Prepare your talking points", { exact: true }).click();
  await page.getByRole("button", { name: /^(New|Add) argument$/ }).click();
  await page
    .getByLabel("Your argument", { exact: true })
    .fill("I shipped an extra module that reduced delivery time for our team.");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(
    page.getByText(
      "I shipped an extra module that reduced delivery time for our team.",
      { exact: true },
    ),
  ).toBeVisible();
  await page.getByRole("button", { name: "Edit", exact: true }).first().click();
  await page.getByLabel("Title", { exact: true }).fill(title + " room edit");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(
    page.getByRole("heading", { name: title + " room edit", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Delete negotiation", exact: true })
    .click();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: title + " room edit", exact: true }),
  ).toBeVisible();
});
test("conversation, assessment, fork, deal, outcome, feedback and saved history", async ({
  page,
  request,
}) => {
  // The web gateway allows 60 saves a minute, and the set-up test before this
  // one uses most of them. Start with a full allowance.
  await page.waitForTimeout(61_000);
  const s = await make(request);
  await page.goto(`/scenario/${s.id}`);
  await page
    .getByRole("button", { name: "Start practice chat", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Enter practice chat", exact: true })
    .click();
  await expect(page).toHaveURL(/\/attempt\/\d+/);
  const id = Number(page.url().match(/attempt\/(\d+)/)![1]);
  const times: number[] = [];
  for (const text of [
    "I would like to discuss my salary and responsibilities.",
    "I delivered two extra modules that saved the team an entire week of work and supported the release outside my assigned responsibilities.",
  ]) {
    await page
      .getByLabel(`Your reply to ${s.counterpart}…`, { exact: true })
      .fill(text);
    const begin = Date.now();
    const response = page.waitForResponse(
      (r) =>
        r.url().endsWith(`/attempts/${id}/rounds`) &&
        r.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Send", exact: true }).click();
    const r = await response;
    expect(r.status(), await r.text()).toBe(201);
    times.push(Date.now() - begin);
    await expect(page.getByText(text, { exact: true })).toBeVisible();
  }
  const t = await (await request.get(`${BACKEND}/attempts/${id}`)).json();
  expect(t.rounds[1].assessment).toBe("assessed");
  expect(
    t.rounds.every((r: { reply_source: string }) => r.reply_source === "ai"),
  ).toBeTruthy();
  await page
    .getByRole("button", { name: "Try a different answer here", exact: true })
    .last()
    .click();
  await page
    .getByLabel("Your new answer for round 2", { exact: true })
    .fill(
      "A competing employer has offered better terms, and I can take ownership of onboarding in return for a better salary.",
    );
  const forkReply = page.waitForResponse(
    (r) =>
      r.url().endsWith(`/attempts/${id}/fork`) &&
      r.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Branch from here", exact: true })
    .click();
  expect((await forkReply).status()).toBe(201);
  await expect(page).not.toHaveURL(new RegExp(`/attempt/${id}$`));
  await page.getByRole("button", { name: "Walk away", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "No deal this time." }),
  ).toBeVisible();
  await page.goto(`/attempt/${id}`);
  await page
    .getByRole("button", { name: "Accept this offer", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Terms at a glance", exact: true }),
  ).toBeVisible();
  const begin = Date.now();
  const feedbackReply = page.waitForResponse(
    (r) =>
      r.url().endsWith(`/attempts/${id}/feedback`) &&
      r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Get feedback", exact: true }).click();
  const fb = await feedbackReply;
  expect(fb.status(), await fb.text()).toBe(201);
  const feedbackMs = Date.now() - begin;
  await expect(page.getByText("Next time", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Next time", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Back to the conversation" }).click();
  await expect(
    page.getByRole("button", { name: "Send", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Try a different answer here" }),
  ).toHaveCount(2);
  console.log(
    JSON.stringify({ gemmaRoundMs: times, gemmaFeedbackMs: feedbackMs }),
  );
});
test("failure preserves message, prevents duplicate uncertain send, and handles offline navigation", async ({
  page,
  request,
  context,
}) => {
  const s = await make(request, "React E2E failures");
  const t = await (
    await request.post(`${BACKEND}/scenarios/${s.id}/attempts`)
  ).json();
  await page.goto(`/attempt/${t.id}`);
  await page.route(`**/api/attempts/${t.id}/rounds`, (r) =>
    r.fulfill({
      status: 503,
      contentType: "application/json",
      body: '{"detail":"AI service unavailable"}',
    }),
  );
  await page
    .getByLabel(`Your reply to ${s.counterpart}…`)
    .fill("Keep my unsent message");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "your message was not sent",
  );
  await expect(page.getByLabel("Your unsent message")).toHaveValue(
    "Keep my unsent message",
  );
  expect(
    (await (await request.get(`${BACKEND}/attempts/${t.id}`)).json())
      .rounds_used,
  ).toBe(0);
  await page.unroute(`**/api/attempts/${t.id}/rounds`);
  await page.route(`**/api/attempts/${t.id}/rounds`, (r) => r.abort("failed"));
  await page.getByRole("button", { name: "Send again", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("may have been saved");
  await expect(
    page.getByRole("button", { name: "Send again", exact: true }),
  ).toBeDisabled();
  await context.setOffline(true);
  await expect(page.getByRole("alert").first()).toContainText("You're offline");
  await page.getByRole("link", { name: "How it works", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "How it works", exact: true }),
  ).toBeVisible();
  await context.setOffline(false);
});
test("desktop and mobile navigation, local assets and separate warm navigation timing", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const durations: number[] = [];
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(
      page.getByRole("heading", {
        name: "What would you trade for more?",
        exact: true,
      }),
    ).toBeVisible();
    await expect(page.getByText("Loading your negotiations…")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: `test-results/react-home-${width}.png`,
      fullPage: true,
    });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    for (let n = 0; n < 3; n++) {
      for (const [name, heading] of [
        ["My negotiations", "My negotiations"],
        ["How it works", "How it works"],
        ["Home", "What would you trade for more?"],
      ]) {
        if (width === 390)
          await page
            .getByRole("button", { name: "Navigation", exact: true })
            .click();
        const start = performance.now();
        await page.getByRole("link", { name, exact: true }).click();
        await expect(
          page.getByRole("heading", { name: heading, exact: true }),
        ).toBeVisible();
        durations.push(performance.now() - start);
      }
    }
  }
  expect(errors).toEqual([]);
  const sorted = [...durations].sort((a, b) => a - b);
  const result = {
    sampleCount: durations.length,
    navigationMs: durations,
    medianMs: sorted[Math.floor(sorted.length / 2)],
    scope:
      "Warm local Chromium, static React shell visible; excludes startup, API readiness and AI latency.",
  };
  console.log(JSON.stringify(result));
  writeFileSync(
    "test-results/navigation.json",
    JSON.stringify(result, null, 2),
  );
});
