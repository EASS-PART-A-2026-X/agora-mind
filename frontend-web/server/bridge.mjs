import { timingSafeEqual } from "node:crypto";

const ROUTES = {
  GET: /^\/api\/(health|scenarios|scenarios\/\d+(\/(summary|arguments))?|attempts|attempts\/\d+(\/(outcome|feedback))?|labels|profile|profile\/images|profile\/images\/\d+|draft)$/,
  POST: /^\/api\/(scenarios|scenarios\/\d+\/(copy|arguments|attempts)|attempts\/\d+\/(rounds|fork|close|feedback)|items\/check|labels|profile\/images)$/,
  PATCH: /^\/api\/(scenarios\/\d+|arguments\/\d+|profile)$/,
  PUT: /^\/api\/draft$/,
  DELETE:
    /^\/api\/(scenarios\/\d+|arguments\/\d+|attempts\/\d+|labels\/\d+|profile\/images\/\d+|draft)$/,
};
const CACHE_KEY = "public-upstream";
const MAX_BODY = 400_000;

export function validUpstream(value) {
  return (
    typeof value === "string" &&
    /^https:\/\/[a-z0-9-]+\.(app\.lhr\.life|trycloudflare\.com|[a-z0-9-]+\.ts\.net)$/.test(
      value,
    )
  );
}

function json(detail, status) {
  return Response.json(
    { detail },
    { status, headers: { "Cache-Control": "no-store" } },
  );
}

async function boundedBody(request, maxSize) {
  if (!request.body) return undefined;
  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > maxSize) {
      await reader.cancel();
      throw new RangeError("Request too large");
    }
    chunks.push(Buffer.from(value));
  }
  return Buffer.concat(chunks);
}

export function createBridge({ cache, secret, fetcher = fetch }) {
  return async function handle(request) {
    const url = new URL(request.url);
    // A shared function plus an explicit rewrite also covers nested API paths
    // on Vercel's plain Vite/Node deployment (filesystem catch-alls do not).
    const path = url.searchParams.has("__agora_path")
      ? "/api/" + url.searchParams.get("__agora_path")
      : url.pathname;
    url.searchParams.delete("__agora_path");
    const registering = path === "/api/_bridge";
    const write = request.method !== "GET";
    if (registering) {
      if (request.method !== "POST") return json("Not found", 404);
      const supplied = request.headers.get("authorization") || "";
      const expected = `Bearer ${secret || ""}`;
      const suppliedBytes = Buffer.from(supplied);
      const expectedBytes = Buffer.from(expected);
      if (
        !secret ||
        secret.length < 32 ||
        suppliedBytes.length !== expectedBytes.length ||
        !timingSafeEqual(suppliedBytes, expectedBytes)
      )
        return json("Not authorized", 401);
      try {
        const body = JSON.parse((await boundedBody(request, 2048)).toString());
        if (body.url === null) {
          await cache.delete(CACHE_KEY);
          return Response.json(
            { status: "ok" },
            { headers: { "Cache-Control": "no-store" } },
          );
        }
        if (!validUpstream(body.url)) return json("Invalid upstream", 400);
        // No key, cookies, user text or authorization is sent to the tunnel.
        const health = await fetcher(`${body.url}/api/health`, {
          redirect: "manual",
          signal: AbortSignal.timeout(8000),
        });
        if (health.status !== 200 || (await health.json()).status !== "ok") {
          return json("Practice server unavailable", 503);
        }
        await cache.set(CACHE_KEY, body.url, { ttl: 900 });
        return Response.json(
          { status: "ok" },
          { headers: { "Cache-Control": "no-store" } },
        );
      } catch (error) {
        return json(
          error instanceof RangeError
            ? "Request too large"
            : "Practice server unavailable",
          error instanceof RangeError ? 413 : 503,
        );
      }
    }
    if (!ROUTES[request.method]?.test(path)) return json("Not found", 404);
    if (write && request.headers.get("origin") !== url.origin) {
      return json("Open the app from its configured website.", 403);
    }
    try {
      const upstream = await cache.get(CACHE_KEY);
      if (!validUpstream(upstream))
        return json(
          "The practice server is connecting. Wait, then reload.",
          503,
        );
      const body = write ? await boundedBody(request, MAX_BODY) : undefined;
      const headers = new Headers();
      for (const name of ["content-type", "x-analytics-id"]) {
        if (request.headers.has(name))
          headers.set(name, request.headers.get(name));
      }
      // The real browser origin was checked above. Caddy checks this hop's
      // origin too; neither browser credentials nor bridge keys cross it.
      if (write) headers.set("origin", upstream);
      const result = await fetcher(`${upstream}${path}${url.search}`, {
        method: request.method,
        headers,
        body,
        redirect: "manual",
        signal: AbortSignal.timeout(150000),
      });
      if (result.status >= 300 && result.status < 400)
        return json("Unexpected server response", 502);
      return new Response(result.body, {
        status: result.status,
        headers: {
          "Content-Type":
            result.headers.get("content-type") || "application/json",
          "Cache-Control": "no-store",
          "X-Content-Type-Options": "nosniff",
        },
      });
    } catch (error) {
      if (error instanceof RangeError)
        return json("That request is too large.", 413);
      // A write may have committed. Never retry it or claim it was not saved.
      return json(
        write
          ? "Your change may have been saved. Reload the page to check before trying again."
          : "The practice server is unavailable. Wait, then reload.",
        write ? 504 : 503,
      );
    }
  };
}
