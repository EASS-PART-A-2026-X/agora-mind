// The production proxy handler, an in-memory test cache and the tmpfs stack.
// No Vercel credentials, public tunnel, Google calls or real data are used.
import { execFileSync } from "node:child_process";
import { createServer } from "node:http";
import { mkdir, readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import assert from "node:assert/strict";
import { createBridge } from "../../frontend-web/server/bridge.mjs";

const require = createRequire(
  new URL("../../frontend-web/package.json", import.meta.url),
);
const { chromium, expect } = require("@playwright/test");
const container = JSON.parse(
  execFileSync("docker", ["inspect", "agora-e2e-backend-1"], {
    encoding: "utf8",
  }),
)[0];
assert.equal(
  container.Config.Labels["com.docker.compose.project"],
  "agora-e2e",
);
assert(
  container.Mounts.some(
    (m) => m.Type === "tmpfs" && m.Destination === "/app/data",
  ),
);

const origin = "http://localhost:8604";
const backend = "http://localhost:8603";
const store = new Map();
const cache = {
  get: async (key) => store.get(key),
  set: async (key, value) => store.set(key, value),
  delete: async (key) => store.delete(key),
};
const secret = "only-synthetic-e2e-routing-key-".repeat(2);
const handle = createBridge({
  cache,
  secret,
  fetcher: async (url, options) => {
    const source = new URL(url);
    const headers = new Headers(options.headers);
    if (headers.has("origin")) headers.set("origin", backend);
    return fetch(backend + source.pathname + source.search, {
      ...options,
      headers,
    });
  },
});
const dist = path.resolve("frontend-web/dist");
const server = createServer(async (req, res) => {
  try {
    if (req.url.startsWith("/api/")) {
      const chunks = [];
      for await (const chunk of req) chunks.push(chunk);
      const rewritten = new URL(origin + req.url);
      const apiPath = rewritten.pathname.slice("/api/".length);
      rewritten.pathname = "/api/bridge";
      rewritten.searchParams.set("__agora_path", apiPath);
      const reply = await handle(
        new Request(rewritten, {
          method: req.method,
          headers: req.headers,
          ...(req.method !== "GET" && req.method !== "HEAD"
            ? { body: Buffer.concat(chunks) }
            : {}),
        }),
      );
      res.writeHead(reply.status, Object.fromEntries(reply.headers));
      res.end(Buffer.from(await reply.arrayBuffer()));
      return;
    }
    const pathname = new URL(origin + req.url).pathname;
    const file =
      pathname.startsWith("/assets/") || pathname.startsWith("/static/")
        ? path.resolve(dist, "." + pathname)
        : path.join(dist, "index.html");
    if (!file.startsWith(dist + path.sep)) throw Error("Invalid asset path");
    const type = file.endsWith(".js")
      ? "text/javascript"
      : file.endsWith(".css")
        ? "text/css"
        : file.endsWith(".html")
          ? "text/html"
          : file.endsWith(".webp")
            ? "image/webp"
            : "application/octet-stream";
    res.writeHead(200, { "Content-Type": type });
    res.end(await readFile(file));
  } catch {
    res.writeHead(500, { "Content-Type": "application/json" });
    res.end('{"detail":"Synthetic proxy rehearsal failed"}');
  }
});
await new Promise((resolve) => server.listen(8604, "127.0.0.1", resolve));

const call = async (route, method = "GET", body, expected = 200) => {
  const result = await fetch(origin + route, {
    method,
    headers: { Origin: origin, "Content-Type": "application/json" },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  assert.equal(result.status, expected, `${method} ${route}`);
  return expected === 204 ? null : result.json();
};
let scenario, attempt, browser;
try {
  const registration = await fetch(origin + "/api/_bridge", {
    method: "POST",
    headers: { Authorization: `Bearer ${secret}` },
    body: JSON.stringify({ url: "https://synthetic.app.lhr.life" }),
  });
  assert.equal(registration.status, 200);
  await call("/api/health");
  scenario = (
    await call(
      "/api/scenarios",
      "POST",
      {
        title: "Vercel bridge synthetic rehearsal",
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
      201,
    )
  ).id;
  browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [],
    downloads = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("download", (download) =>
    downloads.push(download.suggestedFilename()),
  );
  await mkdir("frontend-web/test-results", { recursive: true });
  for (const [device, width, height] of [
    ["desktop", 1440, 1000],
    ["mobile", 390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await page.goto(origin);
    await expect(
      page.getByRole("button", { name: "Show all examples", exact: true }),
    ).toBeVisible();
    await expect(page.locator("h1")).toContainText(
      "What would you trade for more?",
    );
    await page.screenshot({
      path: `frontend-web/test-results/vercel-${device}.png`,
      fullPage: true,
    });
    await page.goto(origin + "/negotiations");
    await expect(
      page.getByText("Vercel bridge synthetic rehearsal", { exact: true }),
    ).toBeVisible();
  }
  assert.deepEqual(errors, []);
  assert.deepEqual(downloads, []);
  attempt = (
    await call(`/api/scenarios/${scenario}/attempts`, "POST", undefined, 201)
  ).id;
  const started = performance.now();
  const round = await call(
    `/api/attempts/${attempt}/rounds`,
    "POST",
    {
      user_message:
        "I would like to discuss my salary based on the extra project I delivered.",
    },
    201,
  );
  assert.equal(round.reply_source, "ai");
  console.log(
    `Proxy -> Caddy -> backend -> real local Gemma round: ${((performance.now() - started) / 1000).toFixed(2)}s`,
  );
  await call(`/api/attempts/${attempt}/close`, "POST", { outcome: "NO_DEAL" });
  await call(`/api/attempts/${attempt}/outcome`);
  // A refreshed/rotated route works without rebuilding the frontend.
  await cache.delete("public-upstream");
  await call("/api/health", "GET", undefined, 503);
  await cache.set("public-upstream", "https://replacement.app.lhr.life");
  await call("/api/health");
  console.log(
    "Desktop/mobile proxy entry, deep links, data, local model and route replacement passed.",
  );
} finally {
  try {
    if (attempt) {
      await call(`/api/attempts/${attempt}`, "DELETE", undefined, 204);
      console.log(`Deleted synthetic attempt ${attempt}.`);
    }
    if (scenario) {
      await call(`/api/scenarios/${scenario}`, "DELETE", undefined, 204);
      console.log(`Deleted synthetic scenario ${scenario}.`);
    }
  } finally {
    if (browser) await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
}
