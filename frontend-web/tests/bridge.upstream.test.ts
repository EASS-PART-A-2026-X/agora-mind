import { expect, it } from "vitest";
import { validUpstream } from "../server/bridge.mjs";

it("accepts a fixed Tailscale Funnel address and nothing around it", () => {
  expect(validUpstream("https://synthetic-mac.tail0000.ts.net")).toBe(true);
  for (const value of [
    "http://synthetic-mac.tail0000.ts.net",
    "https://ts.net",
    "https://tail0000.ts.net",
    "https://a.b.c.ts.net",
    "https://synthetic-mac.tail0000.ts.net.evil.test",
    "https://synthetic-mac.tail0000.ts.net:8443",
    "https://synthetic-mac.tail0000.ts.net/path",
  ])
    expect(validUpstream(value)).toBe(false);
});
