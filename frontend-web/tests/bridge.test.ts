import { describe, expect, it, vi } from "vitest";
import { createBridge, validUpstream } from "../server/bridge.mjs";

const origin = "https://agora.test";
const upstream = "https://synthetic.app.lhr.life";
const secret = "synthetic-bridge-key-".repeat(3);
function setup(value: unknown = upstream) {
  const cache = {
    get: vi.fn().mockResolvedValue(value),
    set: vi.fn(),
    delete: vi.fn(),
  };
  const fetcher = vi.fn().mockResolvedValue(Response.json({ status: "ok" }));
  return { cache, fetcher, handle: createBridge({ cache, fetcher, secret }) };
}

describe("Vercel API bridge", () => {
  it("preserves nested paths and queries after Vercel's shared-function rewrite", async () => {
    const { handle, fetcher } = setup();
    const result = await handle(
      new Request(
        `${origin}/api/bridge?__agora_path=scenarios/12/summary&limit=50`,
      ),
    );
    expect(result.status).toBe(200);
    expect(fetcher.mock.calls[0][0]).toBe(
      `${upstream}/api/scenarios/12/summary?limit=50`,
    );
  });
  it("accepts only HTTPS tunnel origins, never arbitrary hosts or paths", () => {
    for (const url of [
      "http://localhost:8000",
      "https://example.com",
      `${upstream}/api`,
      `${upstream}@evil.test`,
      "https://x.app.lhr.life.evil.test",
    ])
      expect(validUpstream(url)).toBe(false);
    expect(validUpstream(upstream)).toBe(true);
  });
  it("requires the server key before registering a verified upstream", async () => {
    const { handle, cache, fetcher } = setup(null);
    expect(
      (
        await handle(
          new Request(`${origin}/api/_bridge`, {
            method: "POST",
            body: JSON.stringify({ url: upstream }),
          }),
        )
      ).status,
    ).toBe(401);
    expect(fetcher).not.toHaveBeenCalled();
    const result = await handle(
      new Request(`${origin}/api/_bridge`, {
        method: "POST",
        headers: { Authorization: `Bearer ${secret}` },
        body: JSON.stringify({ url: upstream }),
      }),
    );
    expect(result.status).toBe(200);
    expect(cache.set).toHaveBeenCalledWith("public-upstream", upstream, {
      ttl: 900,
    });
    expect(fetcher.mock.calls[0][1].headers).toBeUndefined();
  });
  it("never caches an expired provider page as an upstream", async () => {
    const { handle, cache, fetcher } = setup(null);
    fetcher.mockResolvedValue(new Response("This tunnel isn't connected"));
    const result = await handle(
      new Request(`${origin}/api/_bridge`, {
        method: "POST",
        headers: { Authorization: `Bearer ${secret}` },
        body: JSON.stringify({ url: upstream }),
      }),
    );
    expect(result.status).toBe(503);
    expect(cache.set).not.toHaveBeenCalled();
  });
  it("checks the browser origin and strips credentials before a write", async () => {
    const { handle, fetcher } = setup();
    for (const value of ["", "https://unrelated.test"]) {
      const denied = await handle(
        new Request(`${origin}/api/scenarios`, {
          method: "POST",
          headers: { Origin: value },
          body: "{}",
        }),
      );
      expect(denied.status).toBe(403);
    }
    expect(fetcher).not.toHaveBeenCalled();
    const result = await handle(
      new Request(`${origin}/api/scenarios`, {
        method: "POST",
        headers: {
          Origin: origin,
          Authorization: "secret",
          Cookie: "private=value",
          "Content-Type": "application/json",
          "X-Analytics-Id": "abc",
        },
        body: "{}",
      }),
    );
    expect(result.status).toBe(200);
    const [, options] = fetcher.mock.calls[0];
    expect(options.headers.get("authorization")).toBeNull();
    expect(options.headers.get("cookie")).toBeNull();
    expect(options.headers.get("origin")).toBe(upstream);
    expect(options.headers.get("x-analytics-id")).toBe("abc");
    expect(options.body.toString()).toBe("{}");
  });
  it("returns a clear unavailable state when the registration expires", async () => {
    const { handle, fetcher } = setup(null);
    expect((await handle(new Request(`${origin}/api/health`))).status).toBe(
      503,
    );
    expect(fetcher).not.toHaveBeenCalled();
  });
  it("forwards reads and query strings but never arbitrary routes", async () => {
    const { handle, fetcher } = setup();
    expect((await handle(new Request(`${origin}/api/docs`))).status).toBe(404);
    await handle(new Request(`${origin}/api/scenarios?limit=50`));
    expect(fetcher.mock.calls[0][0]).toBe(`${upstream}/api/scenarios?limit=50`);
  });
  it("limits payloads and never retries an uncertain mutation", async () => {
    const { handle, fetcher } = setup();
    const request = (body: string) =>
      new Request(`${origin}/api/scenarios`, {
        method: "POST",
        headers: { Origin: origin },
        body,
      });
    expect((await handle(request("x".repeat(400001)))).status).toBe(413);
    expect(fetcher).not.toHaveBeenCalled();
    fetcher.mockRejectedValue(new Error("connection closed after commit"));
    const result = await handle(request("{}"));
    expect(result.status).toBe(504);
    expect((await result.json()).detail).toContain("may have been saved");
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});
