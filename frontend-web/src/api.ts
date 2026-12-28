import type { Attempt, Scenario, ScenarioInput, ItemInput } from "./types";
export class ApiError extends Error {
  constructor(
    message: string,
    public status = 0,
    public uncertain = false,
  ) {
    super(message);
  }
}
export function timeoutFor(path: string, method: string) {
  if (method === "POST" && /\/(rounds|fork)$/.test(path)) return 110000;
  if (method === "POST" && path.endsWith("/feedback")) return 145000;
  return 15000;
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const write = method !== "GET";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutFor(path, method));
  try {
    const response = await fetch(`/api${path}`, {
      method,
      signal: controller.signal,
      cache: "no-store",
      headers:
        body instanceof FormData ? {} : { "Content-Type": "application/json" },
      ...(body === undefined
        ? {}
        : { body: body instanceof FormData ? body : JSON.stringify(body) }),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      let message =
        typeof data.detail === "string"
          ? data.detail
          : `Something went wrong (HTTP ${response.status}). Reload the page and try again.`;
      if (Array.isArray(data.detail))
        message = data.detail
          .map(
            (e: { loc: (string | number)[]; msg: string }) =>
              `${e.loc.slice(1).join(" · ")}: ${e.msg}`,
          )
          .join("\n");
      if (response.status === 503)
        message = path.endsWith("/rounds")
          ? "The AI counterpart is unavailable, so your message was not sent. Try again in a minute."
          : path.endsWith("/fork")
            ? "The AI counterpart is unavailable, so the new try was not created. Try again in a minute."
            : "The service is unavailable. Try again in a minute.";
      throw new ApiError(
        message,
        response.status,
        write &&
          response.status >= 500 &&
          ![502, 503].includes(response.status),
      );
    }
    if (response.status === 204) return undefined as T;
    try {
      return (await response.json()) as T;
    } catch {
      throw new ApiError(
        write
          ? "Your change may have been saved. Reload the page to check before trying again."
          : "The server did not answer like the negotiation backend. Reload the page.",
        0,
        write,
      );
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError(
      write
        ? /\/(rounds|fork)$/.test(path)
          ? "Your message may have been saved. Reload the page to check before sending it again."
          : "Your change may have been saved. Reload the page to check before trying again."
        : "Can't reach your negotiations. The server may be waking up. Check your connection, then press Reload.",
      0,
      write,
    );
  } finally {
    clearTimeout(timer);
  }
}
export async function optional<T>(path: string) {
  try {
    return await api<T>(path);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}
export async function all<T>(path: string): Promise<T[]> {
  const rows: T[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await api<T[]>(
      `${path}${path.includes("?") ? "&" : "?"}offset=${offset}&limit=100`,
    );
    rows.push(...page);
    if (page.length < 100) return rows;
  }
}
export const scenarios = () => all<Scenario>("/scenarios");
export const attempts = (id?: number) =>
  all<Attempt>(id ? `/attempts?scenario_id=${id}` : "/attempts");
export const itemBody = (i: ItemInput): ItemInput => ({
  name: i.name,
  unit: i.unit,
  unit_label: i.unit === "CUSTOM" ? i.unit_label : "",
  direction: i.direction,
  start_value: i.start_value,
  target_value: i.target_value,
  walk_away_value: i.walk_away_value,
});
export const scenarioBody = (s: ScenarioInput): ScenarioInput => ({
  title: s.title,
  kind: s.kind,
  kind_label: s.kind === "OTHER" ? s.kind_label : "",
  counterpart: s.counterpart,
  context: s.context,
  difficulty: s.difficulty,
  meeting_at: s.meeting_at,
  counterpart_role: s.counterpart_role,
  counterpart_traits: s.counterpart_traits.map((t) => t.trim()).filter(Boolean),
  items: s.items.map(itemBody),
});
