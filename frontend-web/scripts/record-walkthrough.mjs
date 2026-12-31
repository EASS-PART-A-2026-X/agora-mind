// Record only against the isolated Docker e2e stack. Never point this at production.
// Run from frontend-web: node scripts/record-walkthrough.mjs
import { chromium, expect, request } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "../..");
const base = "http://localhost:8603";
const backend = "http://localhost:8100";
const work = "/private/tmp/agora-walkthrough";
const output = resolve(root, "frontend-web/public/static");
mkdirSync(work, { recursive: true });
const container = JSON.parse(
  execFileSync("docker", ["inspect", "agora-e2e-backend-1"], {
    encoding: "utf8",
  }),
)[0];
if (
  container.Config.Labels["com.docker.compose.project"] !== "agora-e2e" ||
  !container.Mounts.some(
    (m) => m.Type === "tmpfs" && m.Destination === "/app/data",
  )
) {
  throw new Error("Recording requires agora-e2e and its tmpfs database.");
}
const api = await request.newContext({ baseURL: backend, timeout: 150000 });
const before = await (await api.get("/scenarios?limit=100")).json();
if (before.some((s) => !s.is_example))
  throw new Error("Use a clean e2e stack for this recording.");
if ((await api.get("/draft")).status() !== 404)
  throw new Error("Use a clean e2e stack without a draft.");
const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1440, height: 800 },
  recordVideo: { dir: work, size: { width: 1440, height: 800 } },
  reducedMotion: "reduce",
});
await context.addInitScript(() => {
  addEventListener("DOMContentLoaded", () => {
    const dot = document.createElement("div");
    dot.style.cssText =
      "position:fixed;width:28px;height:28px;border:2px solid #a68134;border-radius:50%;background:#d5b45d33;pointer-events:none;z-index:99999;transform:translate(-50%,-50%);left:-50px;top:-50px";
    document.body.append(dot);
    addEventListener("mousemove", (e) => {
      dot.style.left = `${e.clientX}px`;
      dot.style.top = `${e.clientY}px`;
    });
  });
});
const page = await context.newPage();
page.setDefaultTimeout(20000);
const video = page.video();
const epoch = Date.now();
const now = () => (Date.now() - epoch) / 1000;
const segments = [];
const hold = (ms) => page.waitForTimeout(ms);
const button = (name) => page.getByRole("button", { name, exact: true });
const link = (name) => page.getByRole("link", { name, exact: true });
const heading = (name) => page.getByRole("heading", { name, exact: true });
const label = (name) => page.getByLabel(name, { exact: true });
async function scene(caption, action, linger = 3000) {
  const start = now();
  await action();
  await hold(linger);
  segments.push({ start, end: now(), caption });
}
async function answer(text) {
  await label("Type your answer…").fill(text);
  await button("Send answer").click();
  await expect(button("Checking…")).toHaveCount(0);
}
let sid;
let aid;
let success = false;
try {
  await page.goto(base);
  await expect(link("Practise this")).toHaveCount(3);
  await page.evaluate(() => document.fonts.ready);
  await scene(
    "Welcome to Agora Mind. Rehearse a real negotiation before you have it.",
    async () => {
      await page.evaluate(() => scrollTo(0, 0));
    },
    3500,
  );
  mkdirSync(resolve(output, "how-it-works"), { recursive: true });
  await page.screenshot({ path: `${work}/poster.png` });
  await scene(
    "Start with one of the three featured examples.",
    async () => {
      await page.locator(".practice-heading").scrollIntoViewIfNeeded();
    },
    3500,
  );
  await scene(
    "Press + to discover more examples, or create your own scenario.",
    async () => {
      await button("+ Show all examples").click();
      await expect(link("Practise this")).toHaveCount(10);
      await page.evaluate(() => scrollBy(0, 180));
    },
    4500,
  );
  await scene(
    "My negotiations brings together all your negotiations and their progress.",
    async () => {
      await link("My negotiations").click();
      await expect(heading("My negotiations")).toBeVisible();
    },
    4500,
  );
  await scene(
    "Filter by In progress, Not started or Finished to find your next conversation.",
    async () => {
      await page.getByRole("button", { name: /^Not started/ }).click();
      await hold(1000);
      await page.getByRole("button", { name: /^All / }).click();
    },
    3000,
  );
  await scene(
    "Choose New negotiation. Give it a title and name your counterpart.",
    async () => {
      await link("New negotiation").click();
      await answer("A raise conversation");
      await answer("Alex");
    },
    2000,
  );
  await scene(
    "Pick the negotiation type and the term you want to discuss.",
    async () => {
      await button("Job terms").click();
      await button("Salary").click();
      await button("Money").click();
      await button("Higher is better (like a salary)").click();
    },
    1800,
  );
  await scene(
    "Set the current salary to 18,000 and your target to 21,000.",
    async () => {
      await answer("18000");
      await answer("21000");
    },
    2000,
  );
  await scene(
    "Your floor is the least you would accept. Here, it is 19,000.",
    async () => {
      await answer("19000");
      await button("That's it").click();
      await expect(label("Title")).toBeVisible();
    },
    2000,
  );
  await scene(
    "Review your negotiation: current terms, your floor and your target.",
    async () => {
      await page.locator(".compact-items").scrollIntoViewIfNeeded();
    },
    4000,
  );
  await scene(
    "Create your negotiation when the terms are ready.",
    async () => {
      await button("Create and start practising").scrollIntoViewIfNeeded();
    },
    2500,
  );
  const created = page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/scenarios") && r.request().method() === "POST",
  );
  await button("Create and start practising").click();
  const createdResponse = await created;
  expect(createdResponse.status()).toBe(201);
  sid = (await createdResponse.json()).id;
  await expect(button("Enter practice chat")).toBeVisible();
  await scene(
    "Choose Easy for three rounds, then enter the practice chat.",
    async () => {
      await button("Easy · 3 rounds").click();
      await hold(1200);
      await button("Enter practice chat").click();
      await expect(page).toHaveURL(/\/attempt\/\d+/);
    },
    2500,
  );
  aid = Number(page.url().match(/attempt\/(\d+)/)[1]);
  const messages = [
    "I would like to discuss raising my monthly salary to 21,000 to reflect my additional responsibilities.",
    "I took ownership of client onboarding and cut setup time by 30%. That lets the team bring new clients on faster without adding headcount.",
    "I can document the onboarding process and train a backup this quarter, so the team can scale without relying on one person. Could we reflect that commitment in my salary?",
  ];
  const captions = [
    "Round 1 of 3: open with a clear request. The first offer starts at the current terms.",
    "Round 2 of 3: explain the value you bring. Give evidence the other side can use.",
    "Round 3 of 3: offer a practical commitment that addresses their interests.",
  ];
  for (let i = 0; i < messages.length; i++) {
    await scene(
      captions[i],
      async () => {
        await label("Your reply to Alex…").scrollIntoViewIfNeeded();
        await label("Your reply to Alex…").fill(messages[i]);
      },
      3500,
    );
    const reply = page.waitForResponse(
      (r) =>
        r.url().endsWith(`/attempts/${aid}/rounds`) &&
        r.request().method() === "POST",
      { timeout: 150000 },
    );
    await button("Send").click();
    const response = await reply;
    expect(response.status(), await response.text()).toBe(201);
    await expect(page.locator(".round")).toHaveCount(i + 1);
    await scene(
      i === 0
        ? "Alex responds with the opening offer. You can accept an offer beside the reply box."
        : "Read Alex’s reply and the latest offer before deciding what to say next.",
      async () => {
        await page.locator(".round").last().scrollIntoViewIfNeeded();
      },
      6500,
    );
  }
  await scene(
    "All three Easy rounds are complete. Accept this offer or walk away beside the conversation.",
    async () => {
      await button("Accept this offer").scrollIntoViewIfNeeded();
    },
    3500,
  );
  await button("Accept this offer").click();
  await expect(heading("Coach feedback")).toBeVisible();
  await scene(
    "Close the try to see the outcome and request your coach’s review.",
    async () => {
      await page.evaluate(() => scrollTo(0, 0));
    },
    4000,
  );
  const feedback = page.waitForResponse(
    (r) =>
      r.url().endsWith(`/attempts/${aid}/feedback`) &&
      r.request().method() === "POST",
    { timeout: 160000 },
  );
  await button("Get feedback").click();
  const feedbackResponse = await feedback;
  expect(feedbackResponse.status(), await feedbackResponse.text()).toBe(201);
  await expect(page.getByText("Next time", { exact: true })).toBeVisible();
  await scene(
    "Coach feedback: a concrete next step, what worked and what you could try.",
    async () => {
      await heading("Coach feedback").scrollIntoViewIfNeeded();
    },
    8000,
  );
  await scene(
    "Review each round to understand your tactics and how the counterpart responded.",
    async () => {
      await page
        .getByText("Review your messages by round", { exact: true })
        .click();
      await page
        .getByText("Review your messages by round", { exact: true })
        .scrollIntoViewIfNeeded();
      await page.evaluate(() => scrollBy(0, 220));
    },
    9000,
  );
  await scene(
    "Practise again or branch from an earlier round to try a better approach.",
    async () => {
      await button("Practise again").scrollIntoViewIfNeeded();
    },
    4000,
  );
  const attempt = await (await api.get(`/attempts/${aid}`)).json();
  expect(attempt.rounds_used).toBe(3);
  expect(attempt.status).toBe("DEAL");
  expect(attempt.rounds.every((r) => r.reply_source === "ai")).toBe(true);
  writeFileSync(`${work}/attempt.json`, JSON.stringify(attempt, null, 2));
  writeFileSync(
    `${work}/feedback.json`,
    JSON.stringify(await feedbackResponse.json(), null, 2),
  );
  success = true;
} catch (error) {
  await page.screenshot({ path: `${work}/failure.png`, fullPage: true });
  throw error;
} finally {
  await context.close();
  await browser.close();
  // Discover by the exact title as well if creation succeeded just before an error.
  const current = await (await api.get("/scenarios?limit=100")).json();
  for (const s of current.filter(
    (s) => !s.is_example && s.title === "A raise conversation",
  )) {
    const tries = await (await api.get(`/attempts?scenario_id=${s.id}`)).json();
    for (const t of tries.reverse())
      expect((await api.delete(`/attempts/${t.id}`)).status()).toBe(204);
    expect((await api.delete(`/scenarios/${s.id}`)).status()).toBe(204);
    console.log(`Deleted recording scenario ${s.id}, its tries and feedback.`);
  }
  expect([204, 404]).toContain((await api.delete("/draft")).status());
  await api.dispose();
}
if (!success) throw new Error("Recording did not complete.");
const raw = await video.path();
writeFileSync(
  `${work}/segments.json`,
  JSON.stringify({ raw, segments }, null, 2),
);
const stamp = (seconds) => {
  const ms = Math.round(seconds * 1000);
  return `${String(Math.floor(ms / 3600000)).padStart(2, "0")}:${String(Math.floor(ms / 60000) % 60).padStart(2, "0")}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")},${String(ms % 1000).padStart(3, "0")}`;
};
let elapsed = 0;
const srt = segments
  .map((s, i) => {
    const start = elapsed;
    elapsed += s.end - s.start;
    // Keep captions readable inside the band beneath the recorded site.
    const words = s.caption.split(" ");
    let lines = [""];
    for (const word of words) {
      if ((lines.at(-1) + " " + word).length > 90) lines.push("");
      lines[lines.length - 1] += `${lines.at(-1) ? " " : ""}${word}`;
    }
    return `${i + 1}\n${stamp(start)} --> ${stamp(elapsed)}\n${lines.join("\n")}\n`;
  })
  .join("\n");
writeFileSync(`${work}/captions.srt`, srt);
const filters = segments.map(
  (s, i) =>
    `[0:v]trim=start=${s.start}:end=${s.end},setpts=PTS-STARTPTS[v${i}]`,
);
filters.push(
  segments.map((_, i) => `[v${i}]`).join("") +
    `concat=n=${segments.length}:v=1:a=0,pad=1440:900:0:0:color=0x141210,subtitles=${work}/captions.srt:force_style='FontName=Arial,Fontsize=10,Outline=0,Shadow=0,MarginV=6'[picture]`,
);
filters.push(
  `[1:a]volume=0.3,afade=t=in:st=0:d=2,afade=t=out:st=${Math.max(0, elapsed - 3)}:d=3[sound]`,
);
writeFileSync(`${work}/filters.txt`, filters.join(";\n"));
execFileSync(
  "ffmpeg",
  [
    "-y",
    "-i",
    raw,
    "-stream_loop",
    "-1",
    "-i",
    resolve(output, "audio/how-it-works.mp3"),
    "-filter_complex_script",
    `${work}/filters.txt`,
    "-map",
    "[picture]",
    "-map",
    "[sound]",
    "-c:v",
    "libx264",
    "-preset",
    "medium",
    "-crf",
    "23",
    "-pix_fmt",
    "yuv420p",
    "-r",
    "25",
    "-c:a",
    "aac",
    "-b:a",
    "128k",
    "-t",
    String(elapsed),
    "-movflags",
    "+faststart",
    resolve(output, "how-it-works.mp4"),
  ],
  { stdio: ["ignore", "ignore", "inherit"] },
);
execFileSync(
  "ffmpeg",
  [
    "-y",
    "-i",
    `${work}/poster.png`,
    "-frames:v",
    "1",
    "-quality",
    "85",
    resolve(output, "how-it-works/poster.webp"),
  ],
  { stdio: ["ignore", "ignore", "inherit"] },
);
console.log(
  `Recorded ${elapsed.toFixed(1)}s with ${segments.length} scenes, embedded music and on-screen explanations.`,
);
