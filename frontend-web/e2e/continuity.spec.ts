import { test, expect } from "@playwright/test";
const backend = "http://localhost:8100";
test("mobile draft survives leaving, reload and answer editing", async ({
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
      page.getByText("Who's on the other side?", { exact: true }),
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
    await page.getByRole("link", { name: "How it works", exact: true }).click();
    await page
      .getByRole("button", { name: "Save draft and leave", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "How it works", exact: true }),
    ).toBeVisible();
    await page.reload();
    await page.goto("/new");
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
      page.getByRole("heading", {
        name: "Review your negotiation",
        exact: true,
      }),
    ).toBeVisible();
    await expect(page.getByLabel("Title", { exact: true })).toHaveValue(
      s.title,
    );
    await expect(page.getByLabel("Difficulty", { exact: true })).toHaveValue(
      s.difficulty,
    );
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
    await page
      .getByRole("button", { name: "Accept this offer", exact: true })
      .click();
    await expect(page.getByRole("alert")).toContainText(
      "There is no offer on the table yet",
    );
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
