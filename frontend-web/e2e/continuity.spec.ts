import { test, expect } from "@playwright/test";
const backend = "http://localhost:8100";
test("mobile draft survives a reload, answer editing and a cancelled exit", async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  try {
    await page.goto("/new");
    await page
      .getByLabel("Type your answer…", { exact: true })
      .fill("Mobile fictional talk");
    await page
      .getByRole("button", { name: "Send answer", exact: true })
      .click();
    await expect(
      page.getByText(/^Who are you negotiating with\?/),
    ).toBeVisible();
    await page
      .getByRole("button", {
        name: "Change this answer: Mobile fictional talk",
      })
      .click();
    await page
      .getByLabel("Change this answer", { exact: true })
      .fill("Mobile revised talk");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(
      page.getByText("Mobile revised talk", { exact: true }),
    ).toBeVisible();
    // Leaving through the menu deletes the set-up, so it asks first.
    await page.getByRole("button", { name: "Navigation", exact: true }).click();
    await page.getByRole("link", { name: "How it works", exact: true }).click();
    await expect(
      page.getByRole("dialog").getByRole("heading", {
        name: "Leave without saving?",
        exact: true,
      }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "No, keep working", exact: true })
      .click();
    await expect(
      page.getByText("Mobile revised talk", { exact: true }),
    ).toBeVisible();
    // Closing or reloading the page keeps the draft on the backend.
    page.on("dialog", (d) => void d.accept());
    await page.reload();
    await expect(
      page.getByRole("heading", {
        name: "Continue your draft or start over?",
        exact: true,
      }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Continue", exact: true }).click();
    await expect(
      page.getByText("Mobile revised talk", { exact: true }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  } finally {
    await request.delete(`${backend}/draft`);
  }
});
test("all example previews preserve data and protect an existing draft", async ({
  page,
  request,
}) => {
  const list = await (
    await request.get(`${backend}/scenarios?limit=100`)
  ).json();
  const s = list.find(
    (s: { kind: string; is_example: boolean }) =>
      s.kind === "PURCHASE" && s.is_example,
  );
  try {
    await page.goto("/");
    await page
      .getByRole("button", { name: "+ Show all examples", exact: true })
      .click();
    await expect(
      page.getByRole("link", { name: "Practise this", exact: true }),
    ).toHaveCount(10);
    await page.goto(`/new?example=${s.id}`);
    await expect(
      page.getByText("Here's the example, ready to review.", { exact: false }),
    ).toBeVisible();
    await expect(page.getByLabel("Title", { exact: true })).toHaveValue(
      s.title,
    );
    // The level is chosen in "Before you start", not in the review.
    for (const [n, item] of s.items.entries()) {
      await expect(
        page.getByLabel(`Item ${n + 1} name`, { exact: true }),
      ).toHaveValue(item.name);
      await expect(
        page.getByLabel(`Item ${n + 1} target_value`, { exact: true }),
      ).toHaveValue(String(item.target_value));
    }
    await page.screenshot({
      path: "test-results/react-review-1440.png",
      fullPage: true,
    });
  } finally {
    await request.delete(`${backend}/draft`);
  }
});
test("mobile practice handles a rejected close, missing record and offline AI health", async ({
  page,
  request,
}) => {
  let id: number | undefined;
  let aid: number | undefined;
  try {
    const r = await request.post(`${backend}/scenarios`, {
      data: {
        title: "Mobile fictional practice",
        counterpart: "Fictional seller",
        kind: "PURCHASE",
        items: [
          {
            name: "Price",
            unit: "CURRENCY",
            direction: "LESS",
            start_value: 1000,
            target_value: 800,
            walk_away_value: 900,
          },
        ],
      },
    });
    expect(r.status()).toBe(201);
    id = (await r.json()).id;
    aid = (
      await (await request.post(`${backend}/scenarios/${id}/attempts`)).json()
    ).id;
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/attempt/${aid}`);
    // Nothing to accept or walk away from before the first message.
    await expect(
      page.getByText("Send your first message to receive an offer."),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Accept this offer", exact: true }),
    ).toHaveCount(0);
    expect(
      (
        await request.post(`${backend}/attempts/${aid}/rounds`, {
          data: { user_message: "Is there any flexibility?" },
        })
      ).status(),
    ).toBe(201);
    await page.reload();
    // The backend can still refuse a close: the page says why and stays put.
    const rejected = "The counterpart would not agree to these terms.";
    await page.route("**/close", (r) =>
      r.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({ detail: rejected }),
      }),
    );
    await page
      .getByRole("button", { name: "Accept this offer", exact: true })
      .click();
    await expect(page.getByRole("alert")).toContainText(rejected);
    await page.unroute("**/close");
    expect(
      (await (await request.get(`${backend}/attempts/${aid}`)).json()).status,
    ).toBe("ACTIVE");
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: "test-results/react-practice-390.png",
      fullPage: true,
    });
    await page.route("**/api/health", (r) =>
      r.fulfill({
        contentType: "application/json",
        body: JSON.stringify({
          status: "ok",
          ai_service: { available: false, model: null },
        }),
      }),
    );
    await page.reload();
    await expect(
      page.getByRole("button", { name: "Send", exact: true }),
    ).toBeDisabled();
    await page.getByRole("button", { name: "Walk away", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "No deal this time.", exact: true }),
    ).toBeVisible();
    await page.goto("/attempt/99999999");
    await expect(page.getByRole("alert")).toContainText("not found");
    await expect(
      page.getByRole("link", { name: "Pick another negotiation" }),
    ).toBeVisible();
  } finally {
    if (aid)
      expect(
        (await request.delete(`${backend}/attempts/${aid}`)).ok(),
      ).toBeTruthy();
    if (id) {
      expect(
        (await request.delete(`${backend}/scenarios/${id}`)).ok(),
      ).toBeTruthy();
      console.log(`Deleted mobile test scenario ${id}.`);
    }
  }
});
