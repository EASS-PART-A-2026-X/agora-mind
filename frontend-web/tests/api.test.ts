import { afterEach, describe, it, expect, vi } from "vitest";
import {
  api,
  all,
  optional,
  itemBody,
  scenarioBody,
  timeoutFor,
  ApiError,
} from "../src/api";
import {
  fresh,
  fitDraft,
  parseNumber,
  remember,
  restore,
} from "../src/setup-state";
afterEach(() => vi.unstubAllGlobals());
function mock(body: unknown, status = 200) {
  const fetch = vi
    .fn()
    .mockResolvedValue(
      new Response(status === 204 ? null : JSON.stringify(body), { status }),
    );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
describe("HTTP boundary", () => {
  it("sends only API fields and waits for confirmation", async () => {
    const fetch = mock({ id: 1 });
    await expect(api("/scenarios", "POST", { title: "Test" })).resolves.toEqual(
      { id: 1 },
    );
    expect(fetch).toHaveBeenCalledWith(
      "/api/scenarios",
      expect.objectContaining({
        method: "POST",
        body: '{"title":"Test"}',
        cache: "no-store",
      }),
    );
  });
  it("does not retry a failed write or claim success", async () => {
    const fetch = vi.fn().mockRejectedValue(new TypeError("lost"));
    vi.stubGlobal("fetch", fetch);
    await expect(
      api("/attempts/1/rounds", "POST", { user_message: "keep me" }),
    ).rejects.toMatchObject({
      uncertain: true,
      message: expect.stringContaining("may have been saved"),
    });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it("explains backend validation without changing business rules", async () => {
    mock(
      {
        detail: [
          {
            loc: ["body", "items", 0],
            msg: "Your floor should be between now and target.",
            type: "floor_out_of_range",
          },
        ],
      },
      422,
    );
    await expect(api("/scenarios", "POST", {})).rejects.toThrow(
      "Your floor should be between now and target.",
    );
  });
  it("does not retry unavailable AI", async () => {
    const f = mock({ detail: "AI service unavailable" }, 503);
    await expect(api("/attempts/1/rounds", "POST", {})).rejects.toThrow(
      "your message was not sent",
    );
    expect(f).toHaveBeenCalledTimes(1);
  });
  it("distinguishes missing optional feedback from outages", async () => {
    mock({ detail: "none" }, 404);
    await expect(optional("/attempts/1/feedback")).resolves.toBeNull();
    mock({}, 503);
    await expect(optional("/attempts/1/feedback")).rejects.toBeInstanceOf(
      ApiError,
    );
  });
  it("handles a bodyless deletion", async () => {
    mock(null, 204);
    await expect(api("/draft", "DELETE")).resolves.toBeUndefined();
  });
  it("reads every page", async () => {
    const f = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify(Array.from({ length: 100 }, (_, i) => i))),
      )
      .mockResolvedValueOnce(new Response("[100]"));
    vi.stubGlobal("fetch", f);
    expect(await all("/attempts?scenario_id=2")).toHaveLength(101);
    expect(f.mock.calls[1][0]).toContain("offset=100&limit=100");
  });
  it("budgets AI separately from reads", () => {
    expect(timeoutFor("/health", "GET")).toBe(15000);
    expect(timeoutFor("/attempts/2/rounds", "POST")).toBeGreaterThan(105000);
    expect(timeoutFor("/attempts/2/feedback", "POST")).toBeGreaterThan(140000);
  });
  it("strips server-only item and scenario fields", () => {
    const s = fresh().answers;
    Object.assign(s, { id: 5, is_example: true, hidden_limit: 999 });
    s.items = [
      {
        name: "Salary",
        unit: "COUNT",
        unit_label: "bad",
        direction: "MORE",
        start_value: 1,
        target_value: 5,
        walk_away_value: 2,
        id: 7,
        hidden_limit: 4,
      } as never,
    ];
    expect(scenarioBody(s)).not.toHaveProperty("id");
    expect(itemBody(s.items[0])).not.toHaveProperty("hidden_limit");
    expect(itemBody(s.items[0]).unit_label).toBe("");
  });
});
describe("drafts", () => {
  it.each([
    ["18k", 18000],
    ["18,000", 18000],
    ["1.5k", 1500],
    ["12.5", 12.5],
    ["2 or more", 2],
    ["2 or less", 2],
  ])("parses %s as a number", (s, n) => expect(parseNumber(s)).toBe(n));
  it.each(["NaN", "Infinity", "hello", "2,3k!", "-1"])("rejects %s", (s) =>
    expect(() => parseNumber(s)).toThrow(),
  );
  it("keeps immutable Undo snapshots", () => {
    const original = fresh();
    original.answers.title = "old";
    const n = remember(original);
    n.answers = { ...n.answers, title: "new" };
    expect(n.history[0].answers.title).toBe("old");
  });
  it("fits the 20KB draft without discarding the current answers", () => {
    let s = fresh();
    s.answers.title = "preserve";
    s.history = Array.from({ length: 30 }, () => ({
      ...fresh(),
      log: [{ role: "you", text: "a".repeat(1000) }],
    }));
    const fitted = fitDraft(s);
    expect(
      new TextEncoder().encode(JSON.stringify(fitted)).length,
    ).toBeLessThanOrEqual(20480);
    expect(fitted.answers.title).toBe("preserve");
    expect(s.history.length).toBe(30);
  });
  it("rejects a draft that cannot fit", () => {
    const s = fresh();
    s.log = [{ role: "you", text: "a".repeat(22000) }];
    expect(() => fitDraft(s)).toThrow("too long");
  });
  it("restores Streamlit draft defaults and all answers", () => {
    const s = restore({
      step: "target",
      answers: { title: "Legacy", items: [{ name: "Price" }] } as never,
      log: [],
    });
    expect(s.step).toBe("target");
    expect(s.answers.title).toBe("Legacy");
    expect(s.answers.difficulty).toBe("MEDIUM");
    expect(s.answers.counterpart_traits).toEqual([]);
  });
});
