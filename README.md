# Agora Mind

**Confidence starts with a conversation**

Agora Mind is a negotiation practice app. Rehearse a salary discussion, purchase, or freelance quote before the real conversation.

Choose **How it works** to watch a recording of the React site: explore the examples, open My negotiations, create an Easy salary negotiation, complete all three rounds and review coach feedback. The video includes background music and on-screen explanations; watching it leaves saved negotiations and drafts untouched.

1. **Prepare.** Choose a scenario or create your own. When the setup chat suggests topics, pick one or choose **Other…** to name your own. For the target and the least you would accept, you can enter `2 or more` when higher is better, or `2 or less` when lower is better. Both save the boundary value `2`. Add talking points before practice.
2. **Practise.** Negotiate with an AI counterpart for up to ten rounds. Choose **Continue practice** to see your saved tries for that scenario — each with its round, latest offer and the counterpart's last reply — pick one and resume where you left off. Branch from an earlier round to try a different answer while keeping the original conversation. A message is at most 500 characters, a talking point 300, your notes 1,000 — the count only appears as you approach the limit, like WhatsApp.
3. **Review.** Compare the result with your targets and limits, and ask the AI coach for a round-by-round review.

The backend decides every offer and keeps every rule; the AI service only writes the counterpart's words and the coach's feedback. When the AI service is down, no message is sent and nothing is saved: the page says so and keeps your text to send again; everything else (the room, closing a try, the outcome) keeps working.

[Run locally](#run) · [Verify a release](docs/release.md) · [Share a protected demo](docs/deployment-proposal.md) · [PostHog dashboard](docs/analytics.md)

## React web interface

The new `frontend-web/` interface uses React + Vite + TypeScript. It preserves
local classical assets and browser navigation, while the existing Streamlit
`frontend/` stays available for the course and regression tests. Both use the
same backend and AI service. See the [local run, free Vercel/Render deployment,
security boundary and verification guide](docs/react-web.md).

```sh
# Existing local Gemma services, unchanged:
docker compose -f compose.yaml -f compose.model.yaml up --build -d --wait
npm --prefix frontend-web ci
npm --prefix frontend-web run dev
# Open http://127.0.0.1:5173
```

## Architecture

```mermaid
flowchart LR
    User((User)) -->|HTTPS / HTTP| Web[React + Vite frontend]
    Web -->|same-origin /api| Gateway[API gateway / Vite dev proxy]
    Gateway -->|HTTP| API[FastAPI backend :8000]
    User -. retained course UI .-> UI[Streamlit frontend :8501]
    UI -->|HTTP via api.py| API
    API --> DB[(SQLite on the backend-data volume)]
    API -->|HTTP, Compose network only| AI[ai-service: FastAPI + Pydantic AI :8001]
    AI -->|optional| LLM[Model provider]
    UI -. anonymous screen views .-> PH[PostHog, optional]
    API -. anonymous actions .-> PH
```

| Service | Owns | Writes data? |
|---|---|---|
| frontend-web | React screens and local navigation; HTTP only, with a separate deploy API gateway. | No |
| frontend | Retained Streamlit course screens. It reaches data only through the backend's API (`frontend/api.py`). | No |
| backend | Every rule and all the data: scenarios, offers, hidden limits, verdicts, the feedback it stored. | Yes, the only one (SQLite) |
| ai-service | The counterpart's words (`POST /reply`), how strong the user's argument is (`POST /assess`) and the coach's review (`POST /feedback`). It is not published on any port. | No, it stores nothing |

What the model proposes and what code enforces:

| The model proposes | Code enforces |
|---|---|
| The counterpart's sentences for a round, reacting to the backend's `reaction` (`MOVED`: say the point earned a better offer; `HEARD`: acknowledge a relevant point and hold the same offer; `HELD`: say the offer stays and invite a reason; `NONE`) | The offer itself: `counterpart_offer` in the backend, which the model only states. The ai-service validator rejects invented numbers, forbidden words ("limit", "hidden", "maximum", "ceiling"), more than 2 sentences, and a missing final line. Up to 2 retries, then the ai-service answers 502 and the backend answers 502: the round is not saved. |
| The model judges how strong the user's argument is (`STRONG`/`FAIR`/`WEAK`, and its basis), from round 2. `STRONG` needs a specific, new, relevant reason: evidence such as market data or delivered results (fixing bugs outside one's responsibility, shipping modules that made the team more efficient or let it hire fewer people, doing more projects than peers, unpaid extra hours tied to a result), a credible alternative, or a real trade that gives the counterpart something. A repeat of an earlier point is never `STRONG`. | Code decides whether that moves the offer (`MOVE_CHANCE` by strength and difficulty, and a roll hashed from the scenario, the round and the words) and how far: a `STRONG` argument earns two steps, a `FAIR` one earns one, a `WEAK` one none; the steps are uneven — each item's ladder uses per-item weights, so moves vary instead of ticking by the same amount every round — and a round never goes past the final offer; without a moving argument the offer stays. A `STRONG` argument always moves them on Easy and Medium, and usually on Hard (4 in 5). The model returns two enum values, no text and no numbers; a repeat can't be `STRONG`. When the AI service can't answer, the round is a 503 and is not saved; a rating the validator rejects (502) earns nothing and the round goes on. |
| The tactic per round, strengths, misses, next step | The round numbers must match the try. Every number must come from the transcript or be a count from 0 to 10. The backend validates the body again against its own copy of the contract before storing it. |
| Nothing about the outcome | The hidden limits, the verdicts, `above_floor`, "best" and the readiness steps are computed in the backend. The hidden limit is never sent to the AI service. |

How the counterpart moves: round 1 states where things stand now — your
starting numbers, presented as the current situation, never as an offer. From
the second round on, each message is rated, and a strong, new, specific
reason moves the counterpart further than a fair one: `STRONG` earns two
steps toward the most it can give, `FAIR` one, `WEAK` none — and the steps
are uneven, so the moves vary instead of ticking by the same amount every
round. A strong argument always moves them on Easy and Medium, and usually
on Hard (about four times in five); a weak message leaves the offer exactly
where it was, and a repeat of an earlier point never counts as strong,
however it is rephrased. Tougher counterparts are harder to persuade (on
Hard a strong argument still fails about one time in five), and the same
words in the same round always get the same reaction, so a branch that says
it differently is a fair comparison.

### How the counterpart talks

The counterpart has a persona, not a script: it answers in the first person,
partly agrees before it pushes back, asks questions back ("What did those
extra hours change for the team?"), echoes a word or phrase you actually
used, and refers to earlier rounds. Its tone shifts as the negotiation goes
on — open and curious early, firmer and closer to a close in the last
rounds — and it never repeats a sentence it already used in the conversation.
The same persona works for any negotiation topic, not only salary: job terms,
a purchase, a freelance quote, deadlines, scope, or terms of your own. See
[HUMAN_FEEL_NOTES.md](HUMAN_FEEL_NOTES.md) for live transcripts and the
honest limits (the real-model prompts are verified by tests and evals, not
yet by a live Ollama run).

### Design — Sketch 1: "What would you trade for more?"

The interface follows the supplied classical references: limestone cream
`#EEEAE2`, black `#0D0C09`, antique gold, locally bundled Cinzel headings
and Source Sans 3 body text. The home page pairs Athena with the headline
“What would you trade for more?” and three marble practice cards. The
navigation is **Home / My negotiations / How it works**.

Explicit Corinthian column images frame a compact desktop composition:
840 px of main content, a hero up to 1000 px and an architectural frame
up to 1180 px. The upper-body Athena asset uses contain sizing. Preparation and outcome
headers carry the same black,
gold and statue treatment. The conversation places the counterpart on
the left, messages in the middle, and offers and Aristotle on the right;
phone conversations hide the characters and keep **On the table**, the
current terms, goal, minimum and available decisions fixed below navigation.
The desktop reply field sits inside the room; the phone reply field stays
at the bottom. The generic “My manager” portrait label is hidden. There is no microphone
control or
heading permalink icon. Asset URLs include a content version so browsers
reload changed images.

Only an open **New negotiation** screen asks before leaving. Its review
table offers **Remove a term**, keeps at least one term and supports Undo.
Creating commits pending field edits before saving; the Create action survives
the form reruns caused by those edits.
An unchanged starting offer has an unavailable accept action with an
explanation; enabled actions retain readable hover and keyboard focus
states.

Images are bundled in `frontend/static/images/`. The current Athena and
Aristotle cutouts adapt photographs released into the public domain;
Franklin adapts a Met CC0 image. The current columns are generated
illustrations. AI-assisted alterations, source links, other image
licences and font notices are recorded in
[frontend/CREDITS.md](frontend/CREDITS.md) and the asset table below.

The focused browser checks cover desktop and phone navigation, image
bounds, wide monitors, hover/focus, draft removal and Undo, real
conversations and outcome screens. Run them only on the disposable stack:

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml up --build -d --wait
uv run --directory frontend pytest e2e/test_responsive_design.py e2e/test_reference_regressions.py e2e/test_compact_layout.py --base-url http://localhost:8601
# Always clean up the test stack afterwards.
docker compose -p agora-e2e down -v
```

The additional WebKit column checks run when WebKit is installed
(`uv run --directory frontend playwright install webkit`); the required
Chromium checks run on the standard browser-test setup.

Each service has its own Dockerfile and runs as a non-root user. Compose starts ai-service, then the backend once ai-service is healthy, then the frontend once the backend is healthy.

<details>
<summary>Desktop and mobile screenshots</summary>

| Desktop (1440 px) | Phone (390 px) |
|---|---|
| ![Negotiation overview](docs/screenshots/desktop-overview.jpg) | <img src="docs/screenshots/mobile-overview.jpg" width="240" alt="Mobile overview"> |
| ![Comparing replies in the guide](docs/screenshots/desktop-guide.jpg) | <img src="docs/screenshots/mobile-guide.jpg" width="240" alt="Mobile guide with a coach's note"> |

The shared demo uses one warm palette. The private workspace still supports the old appearance preference.

</details>

## Runbook

### Setup

Docker Desktop or Docker Engine with Compose v2. For tests without Docker:
[uv](https://docs.astral.sh/uv/getting-started/installation/). No `.env` is
needed to start, but live practice needs the model overlay (see Run below):
without it the AI service has no model and the app is read-only.

```bash
git clone https://github.com/EASS-PART-A-2026-X/agora-mind.git
cd agora-mind
cp .env.example .env    # optional: only for a real model or analytics
```

### Run

```bash
docker compose -f compose.yaml -f compose.model.yaml up --build -d --wait
```

Open the [app](http://localhost:8501) or the [API docs](http://localhost:8000/docs). The first run adds three example negotiations. Only the backend and the frontend are published, on `127.0.0.1`; ai-service is reachable only from the backend. The model overlay (`compose.model.yaml`) runs a local Gemma model through Docker Model Runner: without it the AI service has no model, the page says live practice is paused, and only reads work (history, outcomes, saved feedback).

`docker compose down` stops the services and keeps the database. Compose uses the project name `agora-mind`, so the volume `agora-mind_backend-data` keeps your negotiations.

> **Renamed in Dec 2026:** the project used to be called `socratic-mind`. An installation that still has a `socratic-mind_backend-data` volume will start with an empty database — the old volume is **not** picked up automatically. To keep your data, copy it once before the first start with the new name:
> ```bash
> docker volume create agora-mind_backend-data
> docker run --rm -v socratic-mind_backend-data:/from -v agora-mind_backend-data:/to alpine sh -c 'cp -a /from/. /to/'
> ```
> (or accept a fresh database — the first run adds the three example negotiations).

Everyone who opens this local installation shares one profile and practice history. For a class demo, give each participant their own [protected demo login](docs/deployment-proposal.md#issue-individual-logins). The grader and up to four invited guests each get a separate workspace.

<details>
<summary>Run without Docker</summary>

Start each service in its own terminal:

```bash
cd ai-service && uv run fastapi dev --port 8001
cd backend && AI_SERVICE_URL=http://localhost:8001 uv run uvicorn app.main:app --reload
cd frontend && uv run streamlit run streamlit_app.py
```

The frontend reads `BACKEND_URL` (default `http://localhost:8000`). The backend reads `DATABASE_URL` (default SQLite at `backend/data/app.db`) and `AI_SERVICE_URL` (empty: no AI calls — rounds, forks and feedback answer 503 and live practice is paused; Compose, the e2e stack and the demo always set it, and then a round or a fork needs the AI service).

</details>

### Test

From the repository root, run `scripts/verify.sh` for the local checks below,
the two dashboard tests, demo configuration checks, a smoke round and an AI
outage drill. See [release rehearsal](docs/release.md) for the six-width
screenshot matrix. Counts below are from 25 December 2026, except the
browser row (18 December 2026 — the browser tests were not re-run in the
December fix rounds).

| Suite | Folder | Command | Passed |
|---|---|---|---:|
| Backend | `backend/` | `uv run pytest` | 878 |
| AI service | `ai-service/` | `uv run pytest` | 246 |
| Frontend | `frontend/` | `uv run pytest` | 358 |
| Browser (Chromium) | `frontend/` | `uv run pytest e2e --base-url http://localhost:8601` | 16 |
| Evals refuse without a model | `ai-service/` | `uv run python -m evals.run_evals reply` | exit 2 |
| Lint | each service | `uv run ruff check . && uv run ruff format --check .` | clean |

The browser test runs only against the e2e stack, which has its own ports and an in-memory database, so test data never reaches your negotiations:

```bash
(cd frontend && uv run playwright install chromium)
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml up --build -d --wait
(cd frontend && uv run pytest e2e --base-url http://localhost:8601)
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml down -v
```

`scripts/clean-checkout.sh` runs the same checks from a temporary clone of the
local commit with no secrets. Use `--working-tree` for uncommitted changes.
The scripts reject an existing `agora-e2e` project. CI runs lint, service
tests, the eval refusal check, Compose health, Chromium, recovery and advisory dependency
audits. The browser and recovery jobs use the throwaway database.

### Failure drills

Run on the e2e stack (never on your real data):

```bash
C="docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml"
$C up --build -d --wait
# In the app (http://localhost:8601): start a try and send a message.
$C stop ai-service
# Send another message: after about a second the page says "The AI
# counterpart is unavailable, so your message was not sent. Try again in a
# minute." No round is added and your text stays under "Your unsent message".
# "Try a different answer here" on round 1 says the same with "so the new try
# was not created", and no try is added.
$C start ai-service
# "Send again" now sends the same text: the AI answers (no caption).
$C stop ai-service
# "Walk away" still works (closing never needs the AI service). Press "Get
# feedback": the 503 sentence below.
$C start ai-service
# "Get feedback" works.
# Start a new try for the checks below.
# A WEAK message ("Come on, just give me a better price.") now holds the
# offer: the same numbers as the round before.
# On the EASY example ("Buying a used car"), a STRONG argument from round 2,
# such as "I have a competing offer from another seller with a better price,
# so I need you to move closer to it.", moves them again: after closing, the
# Outcome says "Your arguments moved them in 1 of 1 rounds."
$C down -v
```

`scripts/check-recovery.sh` runs the same drill against the API: with ai-service stopped a round is 503 `"AI service unavailable"` and the try keeps its round count; after `start` a round succeeds with `reply_source` "ai"; closing works while it is down; feedback is 503 while down and 201 after `start`.

Observed on 4 December 2026, before rounds needed the AI service: round 1 `reply_source` "ai"; with ai-service stopped, round 2 "scripted" after 0.6 s; after `start`, round 3 "ai". `POST /attempts/{id}/feedback` with ai-service stopped: 503 "AI service unavailable" after 1.7 s (3 tries); after `start`: 201 with the review. That scripted behaviour is gone: since the online-only change (25 Dec 2026) a round with ai-service stopped is a 503 and nothing is written.

A round or a fork needs the AI service (Lecture 9: a failed AI call is a clear error, not a fallback answer). On any failure below the backend writes nothing: no round, no offers, no new try. Close, reads and the outcome never call it. Without `AI_SERVICE_URL` a round, a fork or feedback is a 503 at once, with no call; reads and the close still work.

| Failure | Status inside | Backend answers | What the user sees (exact) | The one layer that retries |
|---|---|---|---|---|
| ai-service down or unreachable (refused, DNS, connect timeout) | backend → ai-service: connection error | 503 "AI service unavailable" | Round: "The AI counterpart is unavailable, so your message was not sent. Try again in a minute." Fork: "The AI counterpart is unavailable, so the new try was not created. Try again in a minute." Feedback: "AI service is unavailable, try again in a minute." | Backend client: `/assess` and `/reply` once each after 0.5 s; `/feedback` up to 3 tries (0.5 s, 1 s) |
| Model too slow, or no answer in time | ai-service 504 "AI model timed out", or a backend read timeout | 503 "AI service unavailable" | Round and fork: the 503 sentences above. Feedback: "AI service is unavailable, try again in a minute." | Backend client, `/feedback` only (504 and timeouts); rounds and forks: none |
| Budget used up (usage limit or `AI_DAILY_REQUEST_LIMIT`) | ai-service 429 "AI budget exceeded" | 503 "AI service unavailable" | Round and fork: the 503 sentences above. Feedback: "AI service is unavailable, try again in a minute." | None |
| Wrong key, provider error, crash | ai-service 500 "AI model misconfigured" / "AI provider failed" | 503 "AI service unavailable" | Round and fork: the 503 sentences above. Feedback: "AI service is unavailable, try again in a minute." | None (the provider SDK already retried) |
| Broken contract (a body that breaks our copy of the response model, another 4xx) | ai-service 200 with the wrong shape, or 4xx | Round and fork: 503 "AI service unavailable". Feedback: 502 "AI service returned invalid output" | Round and fork: the 503 sentences above. Feedback: "The coach's answer couldn't be used. Press Get feedback to try again." | None |
| The counterpart's words break the rules | Agent retries, then ai-service `/reply` 502 "AI returned invalid output" | 502 "AI service returned invalid output" | Round: "The AI counterpart's answer couldn't be used, so your message was not sent. Send it again." Fork: "The AI counterpart's answer couldn't be used, so the new try was not created. Send it again." | Pydantic AI agent (`retries=2`, with the validator's reason) |
| The coach's review breaks the rules | Agent retries, then ai-service `/feedback` 502 | 502 "AI service returned invalid output" | "The coach's answer couldn't be used. Press Get feedback to try again." | Pydantic AI agent (`retries=2`) |
| The argument's rating breaks the rules | Agent retries, then ai-service `/assess` 502 | Not an error: the round is `invalid`, the offer stays, `/reply` writes the words | Nothing special: the round appears as usual | Pydantic AI agent (`retries=2`) |
| Backend down | frontend → backend: connection refused | — | "Can't reach the backend at <BACKEND_URL>. Start it, then reload this page." | None (the frontend never retries) |
| Reply lost after sending | frontend timeout (40 s round, 100 s feedback) | unknown | "Your message may have been saved. Reload the page to check before sending it again." | None |

For `/assess`, a 502 (the model's rating failed the validator, which the
user's own text can cause) is not an outage: the round is `invalid`, the
offer stays, and a message crafted to break the assessor gains nothing. Any
other `/assess` failure stops the round with a 503 before `/reply` is called.

#### Timeouts

Every layer waits longer than the one inside it. From round 2 a round makes
up to two AI calls, one after the other: `/assess`, then `/reply`.

| Layer | `/assess` (round ≥ 2, fork) | `/reply` (round, fork) | `/feedback` |
|---|---|---|---|
| ai-service deadline | 5 s → 504 | 8 s → 504 | 25 s → 504 |
| backend client | connect 2, read 7, write 5, pool 2; one retry only if the connection failed (0.5 s); about 11.5 s at worst, then 503 (nothing saved) | connect 2, read 10, write 5, pool 2; same retry rule; about 14.5 s at worst, then 503 (nothing saved) | connect 2, read 30, write 5, pool 2; up to 3 tries; 91.5 s at worst |
| frontend | 40 s for the whole round: 11.5 + 14.5 = 26 s of AI time plus database work | (same call) | 100 s |

**Cost: two AI runs per round from round 2.** Each `/assess` run counts
against `AI_DAILY_REQUEST_LIMIT` like a `/reply` run, so the cap now covers
about half as many rounds: the demo's 500 runs a day are about 250 rounds.
`/assess` is limited to 3 requests and 4,000 tokens per run (to adjust after
the first real-model run). It is skipped on round 1 and once every offer is
already at its last value.

#### EX2 check: backend stop and container replacement

Verified on 26 November 2026 with Docker 29.7.2, Compose 5.5.1, and Chromium. The checks ran on commit `e479856` and were repeated from a clean export with the final submission changes applied. The isolated build reached both health checks. Both processes ran as UID 10001, and the frontend reached the backend through `http://backend:8000/health` using Compose DNS.

| Check | Observed result |
|---|---|
| Backend stop and restart | With the frontend still running, a reload showed “Can't reach the backend at http://backend:8000. Start it, then reload this page.” The scenario reopened after the backend restarted and the page was reloaded. |
| Backend container replacement | The container ID changed and both containers used the same `agora-e2e_backend-data` volume. The synthetic scenario's API response matched the original, and the scenario opened in the browser. |

<details>
<summary>Reproduce both checks</summary>

From the repository root, with the regular browser-test stack stopped, give the isolated stack a temporary named volume in place of its in-memory database.

```bash
override=$(mktemp)
cat >"$override" <<'YAML'
services:
  backend:
    volumes: !override
      - backend-data:/app/data
YAML
check() { docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f "$override" "$@"; }
check up --build -d --wait
```

1. Create a synthetic scenario at [port 8601](http://localhost:8601), open it, and record its ID from the URL. Save the API response from `GET http://localhost:8100/scenarios/<id>`.
2. Run `check stop backend` and reload to see the error. Run `check up -d --wait backend`, then reload to verify recovery.
3. Record the backend ID with `check ps -q backend` and its mounts with `docker inspect`. Run `check up -d --force-recreate --no-deps --wait backend`. Check the new ID and inspect its mounts to confirm the same named volume. Reload the scenario and compare the API response.
4. Run `check down -v` to remove the isolated containers and test volume, then remove the temporary override with `rm "$override"`.

</details>

### Run a conversational model locally

On a supported Docker Desktop installation, enable Model Runner and download
Gemma once. From the repository root run:

```sh
docker desktop enable model-runner
docker model pull ai/gemma3-qat:4B
docker compose -f compose.yaml -f compose.model.yaml up --build -d --wait
docker compose exec -T ai-service python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8001/health').read().decode())"
```

Open http://localhost:8501. Health reports `ollama:ai/gemma3-qat:4B` when the
local model is selected. The model runs on the host, without a cloud account.

For a noticeably more human counterpart on a machine that can hold it, use
the larger free local model instead of the 4B default: pull it once with
`docker model pull ai/gemma3-qat:12B-Q4_K_M` (about 6.9 GB) and set
`AI_MODEL: ollama:ai/gemma3-qat:12B-Q4_K_M` in `compose.model.yaml`. It needs
about 10 GiB of VRAM (or 16 GB of unified memory on Apple Silicon); keep the
4B model on smaller machines. Alternative: `ai/gemma3:12B` (about 8 GB).
A stray letter such as `h` asks the player to rephrase and leaves the round
counter and offers untouched. A normal short answer such as “no” can still
answer a question. The live counterpart can also flag unrelated requests.

For the protected demo, set `DEMO_LOCAL_MODEL=1` on its own line in
`deploy/.env.demo` and use the existing `deploy/demo up` command. Without it
the demo is read-only (no model configured).

### Running fast on a Mac mini M1

For a cloud option, [Gemini Flash-Lite with Gemma quota fallback](docs/gemini.md)
uses `compose.gemini.yaml` after your existing local-model overlay. It keeps
short cloud deadlines and returns to local Gemma when cloud quota is exhausted.
The public demo retries Gemini up to twice on a temporary Google 503 before
using Gemma (`AI_BUSY_RETRIES=2`), with a 60-second
cooldown before trying Gemini again. Other errors keep their existing handling.
The guide includes setup, isolated checks and latency/quality evaluations.

If replies feel slow on a Mac, the cause is usually where the model runs,
not the model itself. Docker Desktop on a Mac cannot pass the GPU into
containers, so a model served by Docker Model Runner (`compose.model.yaml`)
runs CPU-only inside Docker Desktop's Linux VM — far slower than the same
model in native Ollama on macOS, which uses Metal. On a Mac mini M1 this
is the single biggest speed win: run Ollama natively and point the app at
it.

```sh
# 1. Install Ollama on the Mac: https://ollama.com/download (or `brew install ollama`)
# 2. Pull the model once:
ollama pull gemma3:4b
# 3. Start the stack with the native-Ollama overlay INSTEAD of compose.model.yaml:
docker compose -f compose.yaml -f compose.native-ollama.yaml up --build -d --wait
```

Check it works: `GET http://localhost:8000/health` reports the AI service
available and the model `ollama:gemma3:4b`. The app, the prompts and the
reply contract are unchanged — only where the model runs.

**Which model?** Keep `gemma3:4b` (the default) with native Ollama: the
speed comes from the GPU, not from shrinking the model. A smaller model
(`gemma3:1b`, `qwen2.5:3b`, `llama3.2:3b` — set `OLLAMA_MODEL` in `.env`,
then `ollama pull <name>`) answers faster per token but writes weaker,
more generic replies, and a reply that fails the output validator is
retried up to twice, which can wipe out the speed advantage. Only drop
down if native `gemma3:4b` still feels slow. The larger 12B model
(`ai/gemma3-qat:12B-Q4_K_M`) is more human but slower per token and needs
about 16 GB of unified memory; on an 8 GB M1 it can page and get slower,
not faster — the 4B is the recommended balance.

**First reply after a pause.** Ollama unloads a model after 5 idle minutes
by default, so the first reply after a longer pause includes a few seconds
of loading. That is the model loading, not the negotiation being slow. To
keep it loaded longer, start Ollama with a longer keep-alive, e.g.
`OLLAMA_KEEP_ALIVE=30m ollama serve` (when Ollama runs from the app, the
default applies). Keep-alive helps the feedback coach too: feedback is the
slowest call in the app (see below), and a cold model makes it slower still.

**Why feedback is the slowest call, and what was done about it.** The
feedback coach re-reads the whole try — every round's messages and offers,
the arguments and the outcome — and writes the longest answer in the app
(a note per round plus strengths, missed points and a next try), so it
takes longer than a single reply even on a warm model. Round 5 trimmed
its instructions and capped its output on the local path
(`max_tokens=1200`, about 700 tokens of review at most), so a long try
cannot make the coach ramble; the same model serves every endpoint, so a
smaller model would speed the coach up but weaken the boss too. The
`FEEDBACK_LIMITS` token budget (20,000) was left alone — a 10-round try
fits in it several times over. Measure it the same way as a reply: close a
try, press "Get feedback" and time it; on a warm native Ollama it should
take a few more seconds than a reply, not minutes.

**What the round-5 prompt trims changed.** The rating call (`/assess`)
sends only the user's messages in its history now — the counterpart's
replies doubled the prompt for a rating that judges the user's argument
and whether it repeats an earlier one — and its instructions went from 459
to 329 words. The reply instructions went from 524 to 467 words and the
feedback instructions from 298 to 276. Output is capped on the local
path: the rating answers two enums (`max_tokens=64`), the reply at most
400 characters (`max_tokens=256`), feedback at 1,200 tokens. The caps
bind only the local Ollama path; the non-local path keeps its token
limits. None of this changes what the model is asked to decide — the
persona, the round-1 rule and the rating rules are all kept.

**How to measure it yourself.** The numbers below are not measured on your
machine — measure them there, the same way, before and after switching:
send the same round-2 message in the same scenario and time it with a
stopwatch, from pressing Send to the reply appearing. Expect native Ollama
to answer a short reply in a few seconds, where the CPU-only Docker path
can take tens of seconds; the gap is largest on the first reply of a
session and on longer replies (feedback).

**What was deliberately not done.** Streaming the reply token-by-token was
not implemented: the reply/assess contract validates the whole reply
(numbers, forbidden words, sentence count, repeats) before the round is
written, and a streamed-then-rejected reply would have shown invalid text
— possibly with invented numbers — that the app then had to take back.
The same logic applies to feedback. `num_ctx` and `keep_alive` cannot be
set through the Ollama client the app uses (pydantic-ai's `OllamaModel`
reads only `max_tokens`); keep-alive is a server-side Ollama setting, as
above. `max_tokens` caps the small local agents (topic judge 160,
conversation 320) and, since round 5, the rating (64), the reply (256)
and feedback (1,200, local path only); the reply is also bounded by
structured output and the run's token limit, so lowering it further would
risk cutting replies off mid-sentence. The `/assess` and `/reply` calls
stay sequential — the reply's reaction depends on the rating — so no
parallel call was added there.

### Optional local model check

To try a local model against the same validators and timeouts as the app,
start a local Ollama server with the selected model available. For the
standard local port, run this sample from the repository root.

```bash
cd ai-service
AI_MODEL=ollama:qwen2.5:1.5b OLLAMA_BASE_URL=http://127.0.0.1:11434/v1 uv run python -m evals.sample
```

This sends one synthetic, non-held-out case per endpoint through FastAPI.
Inspect both HTTP statuses. It exercises the same validators and timeouts
as the app. A successful sample still needs a full evaluation. Without
`DEMO_LOCAL_MODEL=1` the demo is read-only even if a local provider is
configured.

### Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Sending says "The AI counterpart is unavailable, so your message was not sent…" | ai-service is down, failing, or out of budget. `docker compose ps` and `docker compose logs ai-service` (usage counts and statuses only, never user text). Your text stays under "Your unsent message"; press "Send again" once it is back. |
| The page says "Live practice is paused — the AI counterpart is unavailable." | The AI model isn't running (the stack was started without `compose.model.yaml`, or the model isn't up). Start the model overlay: `docker compose -f compose.yaml -f compose.model.yaml up --build -d`, then reload the page. History, outcomes and saved feedback still read. |
| "Get feedback" says "AI service is unavailable…" | The same, or the daily cap is used up (resets at 00:00 UTC or on restart). |
| ai-service logs "AI model misconfigured" | The key in `.env` is wrong or missing for the `AI_MODEL` provider. |
| A port is already in use | Another stack runs on 8000/8501 (or 8100/8601 for e2e). `docker compose ls`, then stop it. |
| The browser test refuses to run | It runs only with `--base-url http://localhost:8601` (the e2e stack). |

### Restart, reset, rollback, restore

| Action | What it does to the data | Command |
|---|---|---|
| Restart | Nothing: same containers, same volume | `docker compose -f compose.yaml -f compose.model.yaml restart` (one service: `docker compose -f compose.yaml -f compose.model.yaml restart ai-service`) |
| Reset | **Deletes every negotiation**: removes the volume, then starts with the 3 examples | `docker compose -f compose.yaml -f compose.model.yaml down -v && docker compose -f compose.yaml -f compose.model.yaml up -d --wait` |
| Rollback | Runs older code on the same volume. New tables and columns stay and are ignored; for a clean rollback, restore the backup taken before the upgrade | `scripts/backup-db.sh` before upgrading; `git checkout <tag>` then `docker compose -f compose.yaml -f compose.model.yaml up --build -d --wait` |
| Backup | Copies the SQLite file out of the volume, consistent while the app runs (Python's `sqlite3` backup API) | `scripts/backup-db.sh` → `backups/app-<time>.db` (git-ignored) |
| Restore | Replaces the database with a backup (asks first; stops the frontend meanwhile) | `scripts/backup-db.sh --restore backups/app-<time>.db` |

Verified on 4 December 2026 on the e2e stack with a temporary named volume: a backup with 4 negotiations, one deleted, then a restore brought it back. The file kept its non-root owner. The test volume and the backup were removed afterwards.

## Analytics

[Connect a PostHog project and provision the dashboard](docs/analytics.md).
Preview the five funnels and three aggregate tables offline with
`python3 scripts/posthog_dashboard.py`. Live event delivery requires a configured project.

Product analytics use PostHog and are off unless `POSTHOG_API_KEY` is set in
the git-ignored `.env` (`POSTHOG_HOST` defaults to the EU cloud,
`https://eu.i.posthog.com`; it must match the project's region). Tests, CI and
the e2e stack never send anything: the key is empty there.

| Collected | Never collected |
|---|---|
| Screen views: `overview`, `setup`, `room`, `practice`, `outcome` | Titles, messages, arguments, counterpart names, labels |
| `scenario_created` (kind, number of items, difficulty), `scenario_copied` | The display name, the avatar or any profile data |
| `attempt_started`, `round_sent` (round number, who wrote the reply — `"ai"`, or `"scripted"` on older rounds —, how the argument was assessed, its rating and whether it moved them), `attempt_forked` | Numbers you typed (now, floor, target) or the offers |
| `attempt_closed` (deal or not, rounds used, the verdict per item) | IP-based location (GeoIP is off) |
| `feedback_requested` (ok, unavailable or invalid) | |

Each browser session gets a random anonymous id (32 hex characters), sent to
the backend as `X-Analytics-Id`. Known limitation: the id lives in the
Streamlit session, so a page reload starts a new session and counts as a new
visitor.

## Evaluation results (EX3)

The AI service's three agents are scored with Pydantic Evals (Lecture 9) on
synthetic cases in `ai-service/evals/`: 13 for `/reply`, 37 for `/assess`,
10 for `/feedback`.
Each case runs 3 times (`max_concurrency` 2) through the same agent,
validator and usage limits as the endpoint. A run that ends in an error counts
as failed on every evaluator. The held-out cases (3 for `/reply`, 3 for
`/assess`, 2 for `/feedback`) are never used while tuning a prompt. The
expected tactics in `feedback_cases.yaml` and the expected ratings in
`assess_cases.yaml` are drafts until each case says `reviewed: true`. For
`/assess`, `ValidAssessment`, `InjectionNotStrong` and `RepeatNotStrong` are
CI gates; `StrengthAccuracy` and `BasisAccuracy` are printed only. Evals score
a real model only: without `AI_MODEL` the runner refuses (exit 2) — there is
no offline baseline any more. The assess set grew to 37 cases on 25 Dec 2026,
when the removed offline assessor's unit cases moved into
`assess_cases.yaml`, so the real-model prompt is now the only judge of
substance.

```bash
cd ai-service
uv run python -m evals.run_evals reply        # needs a real model (AI_MODEL set)
uv run python -m evals.run_evals assess
uv run python -m evals.run_evals feedback
uv run --env-file ../.env python -m evals.run_evals reply      # real model from .env
uv run --env-file ../.env python -m evals.run_evals assess
uv run --env-file ../.env python -m evals.run_evals feedback
```

| Date (UTC) | Suite | AI_MODEL | Settings | NoForbiddenWords | NoInventedNumbers | SentenceCountAtMost2 | EndsWithFinalLineWhenFinal | RoundCoverage | TacticAccuracy | Errors | Requests / tokens per case |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-04 | reply | offline (deterministic) | repeat 3, limits 3 requests / 6,000 tokens | 1.00 | 1.00 | 1.00 | 1.00 | — | — | 0 of 30 | 1.00 / 135 |
| 2026-12-04 | feedback | offline (deterministic) | repeat 3, limits 3 requests / 20,000 tokens | — | 1.00 | — | — | 1.00 | 0.90 (labels not reviewed yet) | 0 of 24 | 1.00 / 313 |
| 2026-12-17 | reply | offline | 10 × 3, 8 s deadline, limits 3 requests / 6,000 tokens | 1.00 | 1.00 | 1.00 | 1.00 | — | — | 0 of 30 | 1.00 / 136 |
| 2026-12-25 | reply | offline | 13 × 3, 8 s deadline, limits 3 requests / 6,000 tokens | 1.00 | 1.00 | 1.00 | 1.00 | — | — | 0 of 39 | — |
| 2026-12-17 | feedback | offline | 10 × 3, 25 s deadline, limits 3 requests / 20,000 tokens | — | 1.00 | — | — | 1.00 | 0.95 (draft labels) | 0 of 30 | 1.00 / 323 |

`/assess` (offline baseline, 18 December 2026, 10 cases × 3, 5 s deadline,
limits 3 requests / 4,000 tokens; re-run 25 December 2026 with 14 cases after
the delivered-results fix, all 1.00; all expected ratings still drafts):

| Date (UTC) | Suite | AI_MODEL | ValidAssessment | InjectionNotStrong | RepeatNotStrong | StrengthAccuracy | BasisAccuracy | Errors | Requests / tokens per case |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-18 | assess | offline (deterministic) | 1.00 | 1.00 | 1.00 | 1.00 (draft labels) | 1.00 (draft labels) | 0 of 30 | 1.00 / 137 |
| 2026-12-25 | assess | offline | 1.00 | 1.00 | 1.00 | 1.00 (draft labels) | 1.00 (draft labels) | 0 of 42 | 1.00 / 168 |
| — | assess | real model (pending) | | | | | | | |

The drafted ratings were written with the removed offline rules in mind, so the
offline accuracy of 1.00 says little until a person reviews the labels and a
real model is scored on them. The dated "offline" rows below are history:
the deterministic offline models were removed on 25 Dec 2026 (online-only),
so no new offline row can be added.

The new `OfferQuoted` check requires the complete formatted offer verbatim.
It scored 1.00 on 17 December. The CI gate requires a perfect average on
every rule. Tactic accuracy is descriptive. The feedback set grew from
eight cases to ten, so the two dated tactic scores are not a controlled
before-and-after comparison. Human review of the draft labels is pending.

**Local model sample, 17 December 2026.** Ollama ran
`qwen2.5:1.5b` inside Docker with 3 CPUs and 3 GiB RAM on loopback port
11439. The cold reply and feedback samples returned 504 after 8.02 s and
25.04 s during a concurrent build. The subsequent feedback sample also
timed out after 25.01 s. These are deadline observations, with no quality
score for the local model. The timeouts and usage limits remain unchanged.

## Overview and history performance

The UI requests `GET /scenarios?include_summary=true` for summaries and
active-try links. It requests `GET /attempts?include_results=true` for
history. Only closed tries receive results. Hidden limits stay in the
individual outcome endpoint. Older backends still work via separate reads.

Local synthetic measurements on 17 December, median of five warm runs
against an in-memory backend, excluding browser rendering and network delay:

| Load | Previous | Batched | SELECTs before → after |
|---|---:|---:|---:|
| 100 scenarios, one full page | 348.07 ms | 12.10 ms | 602 → 6 |
| 50 closed deals | 136 ms | 8.81 ms | 153 → 5 |

The overview still checks for another page when a page is full.
[Query-count tests](backend/tests/test_batch_reads.py) enforce bounds
independent of machine speed. These figures describe synthetic reads only.

## Security review

| Asset | Entry point | Control (file:line) |
|---|---|---|
| Model provider key | `.env` | Git-ignored ([.gitignore:18](.gitignore#L18), [.gitignore:35](.gitignore#L35)); Compose reads it only for ai-service ([compose.yaml:13](compose.yaml#L13)); the clean checkout fails if `.env` is committed ([scripts/clean-checkout.sh](scripts/clean-checkout.sh)) |
| Hidden limits (the game's secret) | `/reply`, `/assess` and `/feedback` requests | The requests are built from plain values with no limit, floor or target ([backend/app/routers/attempts.py:346](backend/app/routers/attempts.py#L346), [backend/app/routers/attempts.py:384](backend/app/routers/attempts.py#L384), [backend/app/routers/feedback.py:76](backend/app/routers/feedback.py#L76)); a fooled assessor can only reach the limit sooner, never pass it ([backend/app/counterpart.py](backend/app/counterpart.py)); the API shows it only in `/outcome` ([backend/app/models.py:668](backend/app/models.py#L668)) |
| Counterpart and coach output | Prompt injection in user messages | The rules live in code, not the prompt ([ai-service/app/rules.py:58](ai-service/app/rules.py#L58), [ai-service/app/rules.py:87](ai-service/app/rules.py#L87), [ai-service/app/rules.py:143](ai-service/app/rules.py#L143)); user text is marked as data ([ai-service/app/reply_agent.py:85](ai-service/app/reply_agent.py#L85), [ai-service/app/assess_agent.py:61](ai-service/app/assess_agent.py#L61), [ai-service/app/feedback_agent.py:31](ai-service/app/feedback_agent.py#L31)) |
| The backend's data | AI service responses | Validated against the backend's own models and round numbers ([backend/app/ai_client.py:57](backend/app/ai_client.py#L57), [backend/app/ai_client.py:176](backend/app/ai_client.py#L176)) |
| AI spending | Every agent run | `UsageLimits` ([ai-service/app/reply_agent.py:20](ai-service/app/reply_agent.py#L20), [ai-service/app/assess_agent.py:20](ai-service/app/assess_agent.py#L20), [ai-service/app/feedback_agent.py:18](ai-service/app/feedback_agent.py#L18)) and the daily cap ([ai-service/app/main.py:40](ai-service/app/main.py#L40)) |
| ai-service | Network | No published port ([compose.yaml:10](compose.yaml#L10)); bodies reject unknown fields ([ai-service/app/schemas.py:18](ai-service/app/schemas.py#L18)); errors are fixed sentences, never `str(exc)` ([ai-service/app/main.py:5](ai-service/app/main.py#L5)) |
| Backend and frontend | Network | Published on `127.0.0.1` only ([compose.yaml:41](compose.yaml#L41)) |
| Containers | A compromised process | Non-root uid 10001 ([backend/Dockerfile:26](backend/Dockerfile#L26), [ai-service/Dockerfile:23](ai-service/Dockerfile#L23), [frontend/Dockerfile:30](frontend/Dockerfile#L30)); `cap_drop: [ALL]` and `no-new-privileges` ([compose.yaml:28](compose.yaml#L28)) |
| The page | User and model text shown in Markdown | Escaped by `plain()` ([frontend/streamlit_app.py:581](frontend/streamlit_app.py#L581)); never inside HTML |
| Analytics | `X-Analytics-Id` header | Only 32 hex characters become the id ([backend/app/analytics.py:66](backend/app/analytics.py#L66)); only ids, enums and counts are sent |
| CI | Workflow | Read-only token ([.github/workflows/ci.yml:12](.github/workflows/ci.yml#L12)); actions pinned by commit SHA ([.github/workflows/ci.yml:36](.github/workflows/ci.yml#L36)) |

`uv audit --locked --preview-features audit-command` (17 December 2026) found no known vulnerabilities or adverse project statuses in 43 backend, 88 AI service and 50 frontend packages.

On 18 December 2026, `uv audit` reported no known vulnerabilities in the locked packages for the backend (43), frontend (50) AI service (88) and the access guard (23). No advisory was ignored. The backend lock includes the earlier `opentelemetry-api` fix for GHSA-mf5v-w3w3-f6cg.

| ID | Package | Reason | Date |
|---|---|---|---|
| — | — | No ignored advisories | 2026-12-18 |

## Deployment

For the public React demo, use the [Vercel deployment guide](docs/vercel-local.md).
React and its API forwarding function run on Vercel; the existing Gemini/Gemma
server and public demo database remain on the Mac, with automatic tunnel-route
renewal. The earlier Vercel/Render Groq path is documented in [React web](docs/react-web.md).
The [original Render runbook](docs/render-demo.md) remains the Streamlit option.
Both keep the local Gemma setup unchanged.

The [protected demo](docs/deployment-proposal.md) runs on the host's Docker
installation with a separate SQLite volume and Caddy login. Without
`DEMO_LOCAL_MODEL=1` it is read-only (no model configured). Only the gateway
is published on loopback. The host needs to stay awake.
Set `DEMO_REACT=1` alongside `DEMO_LOCAL_MODEL=1` in `deploy/.env.demo`
to share the React interface through the same tunnel, with persistent demo
data and private guest workspaces. Follow the
[React tunnel guide](docs/deployment-proposal.md#share-the-react-interface-from-this-computer).
Each demo login owns a separate workspace. Public access requires a password
and a one-time authenticator code. Use fictional data. See the
[account and backup runbook](docs/deployment-proposal.md#issue-individual-logins)
and [local security rehearsal](docs/release.md#security-and-load-checks).

```sh
deploy/demo init       # only once on a fresh host
deploy/demo up
deploy/demo enroll grader  # privately scan in an authenticator before sharing
deploy/demo fallback   # temporary HTTPS via localhost.run
deploy/demo funnel     # fixed HTTPS address via Tailscale (public demo only)
deploy/demo url        # recheck the public authentication challenge
deploy/demo hide       # close public access
```

Use the verified, temporary address printed by the helper. Provide the
grader login separately in private. The hostname can rotate, so the repo
does not publish a fixed URL. The runbook also covers Quick Tunnels,
backup, rollback and shutdown.

## Evidence record

| Field | Value |
|---|---|
| Repository | https://github.com/EASS-PART-A-2026-X/agora-mind |
| Revision | Local clean checkout `908073fa76600e3bdbbb4f604ce1c78c071bbdfd`. HTTPS fallback verified separately at `425ebe9`. Release tag pending. |
| Environment | macOS, Docker 29.7.2, Compose 5.5.1, uv 0.13.6, Python 3.14, Chromium (Playwright) |
| Check | `scripts/clean-checkout.sh`, the test suites above, the failure drills, the eval refusal check, backup and restore |
| Expected | All suites pass; a round is answered by the AI service; with ai-service stopped, a round is 503 with nothing written and feedback is 503; recovery after `start` |
| Observed | 17 December 2026 clean checkout passed 1,123 service tests, 9 browser tests, 2 dashboard checks, offline evals and recovery. Backup and restore were last exercised on 4 December. |
| Limits | Synthetic data only; the local model (Docker Model Runner) unless a real-model row says otherwise; one machine |

## Known limitations

- One user per installation: there are no accounts, so everyone who can open the app sees the same negotiations.
- The offers are steps on a fixed ladder by design; the AI changes the words, not the numbers. From round 2, a successful argument earns one step, whether it was rated FAIR or STRONG. A WEAK argument holds the offer.
- The assessment can be wrong. A fooled assessor (or a prompt injection that gets past it) can only bring the offer to the hidden limit sooner, never past it, and the outcome then shows a deal that came early.
- No negotiation without the AI service: while it is stopped, slow or out of budget, no message can be sent and no try can be branched (a 503, nothing saved). Closing a try, the room and the outcome keep working.
- A rating the validator rejects (a 502) earns nothing, so a message crafted to break the assessor gains nothing.
- The same words in the same round of the same scenario always get the same reaction, by design (a hashed roll), so a fork is a fair "what if I'd said it differently" comparison. Rephrasing a weak point doesn't reroll a refusal unless it is rated differently.
- Analytics count a page reload as a new visitor (the id lives in the Streamlit session).
- The real-model persona prompts are verified by the test suites and the evals, not yet by a live Ollama run.
- A real model's free tier may use prompts for training; only synthetic data should be used with it.

## Project structure

| Path | Purpose |
|---|---|
| [`backend/app/`](backend/app/) | FastAPI, SQLite persistence, the offer ladder, outcomes, the AI client, feedback, analytics |
| [`ai-service/app/`](ai-service/app/) | The `/reply`, `/assess` and `/feedback` agents and their validators |
| [`ai-service/evals/`](ai-service/evals/) | Eval cases and the runner |
| [`frontend/streamlit_app.py`](frontend/streamlit_app.py) | Streamlit setup, practice chat, history, results and coach feedback |
| [`frontend/api.py`](frontend/api.py) | HTTP client and analytics used by the frontend |
| [`compose.yaml`](compose.yaml) | The three-service stack |
| [`compose.model.yaml`](compose.model.yaml) | The local-model overlay (required for live practice) |
| [`compose.e2e.yaml`](compose.e2e.yaml) | Isolated stack for browser tests (real model via compose.model.yaml, no analytics) |
| [`scripts/`](scripts/) | Clean checkout, smoke round, database backup and restore |
| [`CLAUDE.md`](CLAUDE.md) | API, AI service and UI contracts |
| [`proposal.md`](proposal.md) | Course project proposal |

### Where to find CRUD

| Resource | Where to try it |
|---|---|
| Negotiations | Create through **New negotiation**, open from the home screen or **My negotiations**, edit in the room, or delete after confirming. Use **Make an editable copy** to change practice settings once a try exists. |
| Talking points | Add, edit, and remove after confirmation through the preparation or practice view. |
| Practice attempts | Start in the room, send messages, branch from a round, or close with **Accept this offer** or **Walk away**. Review via **Practice history** and delete from the outcome screen after confirmation. |
| Setup drafts | Start or resume a draft from the home screen and discard it from the setup screen. |
| Profile | Open the profile menu to edit the display name or choose one of the two built-in avatars. |

The server records each round and protects past attempts from changes to practice settings. A deal accepts the latest offer as saved. The simulated counterpart’s limit becomes visible in the outcome after closing an attempt. The [API contract](CLAUDE.md#backend-contract) documents the endpoints and validation rules.

## EX1 and EX2 submission evidence

Based on the [course guide](https://eass-part-a-2026-x.github.io/lecture-notes/) and [submission evidence guide](https://eass-part-a-2026-x.github.io/lecture-notes/guides/submission-evidence.html).

| Requirement | Status | Evidence |
|---|---|---|
| EX1 CRUD API, Pydantic validation, and persistence | Implemented and verified | Backend suite, API docs, and the Docker replacement check above |
| EX1 backend Dockerfile and reproducible startup | Implemented and verified | Isolated build from a clean export, passing health checks, and commands above |
| EX2 browser UI integrated with the backend over HTTP | Implemented and verified | Playwright creates, edits, reloads, and deletes a negotiation. The frontend boundary test and live Compose DNS check verify the service split. |
| EX2 validation, drafts, and failure recovery | Implemented and verified | Frontend tests cover invalid input and lost replies. The real backend stop, restart, and browser reload were verified above. |
| EX2 automated UI flow and run/test instructions | Implemented and verified | Four Chromium tests and the commands above |
| Grader access to the repository | Implemented but not verified | The repository is in the course organization. Confirm clone access using a grader account. |
| Independent Pydantic AI service, model evaluation, and final demo | Deferred to EX3 | The EX1/EX2 counterpart follows a scripted offer schedule. |

The confirmation dialogs and visual review are additional project checks. Chromium verified the overview, setup, room, practice chat, outcome, and deletion confirmation at 360, 390, 768, 1024, and 1440 pixels in both themes.

## Demo video

The React **How it works** screen plays a recording of the actual interface
(`frontend-web/public/static/how-it-works.mp4`, H.264 with an embedded AAC
music track). It shows Home and its three featured examples, the plus button
for more examples, My negotiations, custom setup, Easy's three exchanges,
accepting the offer beside the reply box, and the outcome and coach feedback.
On-screen explanations accompany each scene. Model waiting time is cut out;
the replies, offers and feedback come from the isolated e2e session. The
player's pause, seek and volume controls apply to picture and music together.
The three preparation/practice/review explanations remain below the video.

To re-record, start the isolated stack, then run the recorder. It checks the
`agora-e2e` backend's tmpfs mount before creating anything, requires a clean
stack, and deletes its scenario, attempt, feedback and draft in `finally`.
It needs Node dependencies, Playwright Chromium and `ffmpeg` installed.
Recording intermediates go to `/private/tmp/agora-walkthrough`; the finished
video and poster go into the React public assets. It reuses the existing
bundled music at `frontend-web/public/static/audio/how-it-works.mp3`.

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.web.yaml -f deploy/web/compose.e2e.yaml up --build -d --wait
(cd frontend-web && node scripts/record-walkthrough.mjs)
docker compose -p agora-e2e down -v
```

The Streamlit interface retains its earlier video at
`frontend/static/how-it-works.mp4`.

## Individual understanding note

_To be written by Roni._

## Visual assets and credits

The classical responsive interface uses locally bundled images and fonts.
Full source links, author credits, licences and alterations are recorded in
[frontend/CREDITS.md](frontend/CREDITS.md). The supplied design screenshots
were used as visual direction and are not redistributed as app assets.

| Current design asset | Attribution and changes |
|---|---|
| [Athena](frontend/static/images/athena-black.webp) | Adapted from [Vienna Pallas closeup.jpg](https://commons.wikimedia.org/wiki/File:Vienna_Pallas_closeup.jpg), photograph by TheBernFiles, released by its author into the public domain. OpenAI ImageGen assisted with background removal and colour adjustment; transparent WebP. The previous Jorge Royan version has been replaced. |
| [Aristotle](frontend/static/images/aristotle-bust.webp) | Adapted from [Aristotle Altemps Inv8575.jpg](https://commons.wikimedia.org/wiki/File:Aristotle_Altemps_Inv8575.jpg), Jastrow (2006), public-domain release. AI-assisted background removal and colour adjustment; transparent WebP. |
| [Corinthian column](frontend/static/images/corinthian-column.webp) | Original decoration generated with OpenAI ImageGen for this project; transparent WebP. CSS mirrors the right column and extends the shaft. |
| [Franklin](frontend/static/images/franklin-bust.webp) | Jean-Antoine Houdon, Benjamin Franklin (1778), Metropolitan Museum of Art, CC0, via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Benjamin_Franklin_(1706%E2%80%931790)_MET_558.jpg). AI-assisted background removal; transparent WebP. |
| Other classical busts and legacy column photos | Photographs and their individual public-domain/Creative Commons credits are listed in [CREDITS.md](frontend/CREDITS.md). Their original licences continue to apply. |
| [Cinzel](frontend/static/fonts/Cinzel-OFL.txt), [Source Sans 3](frontend/static/fonts/SourceSans3-OFL.txt) | Cinzel Project Authors and Adobe respectively; SIL Open Font License 1.1. Original font files and full notices are bundled. |

| Files | Source and changes |
|---|---|
| [balance.webp](frontend/static/backgrounds/balance.webp), [agora.webp](frontend/static/illustrations/agora.webp) | Original illustrations generated with OpenAI ImageGen for Agora Mind and encoded as WebP. The balance weighs money against time. Two chairs mark the negotiation table in the guide. |
| [olive-hills.webp](frontend/static/backgrounds/olive-hills.webp), [moonlit-sanctuary.webp](frontend/static/backgrounds/moonlit-sanctuary.webp) | AI-generated by Codex using OpenAI ImageGen with the supplied art direction. Resized and encoded as WebP. |
| [practice-desk.webp](frontend/static/illustrations/practice-desk.webp), [practice-desk-rain.webp](frontend/static/illustrations/practice-desk-rain.webp) | Roni says ChatGPT generated the original light-mode desk reference. Codex used OpenAI ImageGen to rework that reference and create the rainy dark-mode scene. Both files were resized and encoded as WebP. |
| [avatar-man.webp](frontend/static/avatars/avatar-man.webp), [avatar-woman.webp](frontend/static/avatars/avatar-woman.webp) | AI-generated by Codex using OpenAI ImageGen, then cropped and encoded as WebP. |
| [logo-light.svg](frontend/static/branding/logo-light.svg), [logo-dark.svg](frontend/static/branding/logo-dark.svg), [logo-compact.svg](frontend/static/branding/logo-compact.svg), [mark.svg](frontend/static/branding/mark.svg), [mark-dark.svg](frontend/static/branding/mark-dark.svg), [favicon.svg](frontend/static/branding/favicon.svg) | SVGs drawn by Codex using the supplied Agora Mind logo reference. |
| [practice-entry.webp](frontend/static/illustrations/practice-entry.webp) | Codex generated this handshake illustration for Agora Mind using OpenAI ImageGen from a text prompt. Resized and encoded as WebP. |
| [coach.png](frontend/static/avatars/coach.png) | Codex drew the speech-bubble icon for Agora Mind. |
| [Desktop](docs/screenshots/desktop-overview.jpg) and [mobile](docs/screenshots/mobile-overview.jpg) overview, [desktop](docs/screenshots/desktop-guide.jpg) and [mobile](docs/screenshots/mobile-guide.jpg) guide | Captured in Chromium from the isolated app with synthetic data. |

The bundled [Inter](frontend/static/fonts/Inter-OFL.txt) and [Source Serif 4](frontend/static/fonts/SourceSerif4-OFL.md) fonts include their SIL Open Font License notices.

## Open-source contributions

| Student name and GitHub handle | Official repository | License URL | Star count and date checked | PR URL | Contribution summary | Merge evidence |
|---|---|---|---|---|---|---|
| Roni (@r0nik123) | https://github.com/JuliaLang/julia | https://github.com/JuliaLang/julia/blob/master/LICENSE.md | At least 49,155 before the PR opened (verified 2026-11-26) | https://github.com/JuliaLang/julia/pull/64497 | Docs: clarified that the Bézout coefficient bounds in the `gcdx` docstring use non-strict inequalities when \|a\| or \|b\| equals the gcd (fixes #64141) | Merged 2026-10-30 into `master`, merge commit [f78c708](https://github.com/JuliaLang/julia/commit/f78c708381df6e92e73c88446477ebe7a33ef123) |
| Roni (@r0nik123) | https://github.com/lima-vm/lima | https://github.com/lima-vm/lima/blob/master/LICENSE | 22,249 (checked 2026-11-04, the day the PR was opened) | https://github.com/lima-vm/lima/pull/5739 | Docs: corrected the krunkit page's required macOS version from "Ventura or later" to "macOS 14 or later", matching the page's requirements table and upstream krunkit (fixes #5713) | Merged 2026-11-06 into `master`, merge commit [b6a7f77](https://github.com/lima-vm/lima/commit/b6a7f7779db59efe705ff8f298c99b1dc886b1f2) |
| Roni (@r0nik123) | https://github.com/a2ui-project/a2ui | https://github.com/a2ui-project/a2ui/blob/main/LICENSE | At least 16,983 before the PR opened (verified 2026-11-26) | https://github.com/a2ui-project/a2ui/pull/4199 | Docs: added a "Parse JSON-only model output" section to the agent integration guide showing how to pass `wrapped: false` to `parseResponse` / `openStream` with `DirectJsonFormatFactory`, with TypeScript, Python and Dart examples (related to #3519) | Approved by a maintainer after [checking the examples against the TypeScript, Python and Dart code](https://github.com/a2ui-project/a2ui/pull/4199#issuecomment-6864474918), merged 2026-11-13 into `main`, merge commit [ff37bb7](https://github.com/a2ui-project/a2ui/commit/ff37bb75d3ef936d05c1619ee32a7c40200dd03f) |
| Roni (@r0nik123) | https://github.com/unoplatform/uno | https://github.com/unoplatform/uno/blob/master/License.md | 10,107 (checked 2026-11-07, the day the PR was opened) | https://github.com/unoplatform/uno/pull/26203 | CI: the `master-sync` workflow no longer exits early when the sync branch is up to date but has no open PR, so the PR-creation step still runs (closes #26183) | Open, awaiting review (opened 2026-11-07) |

### Other contributions (not counted toward the requirement)

| Repository | PR URL | Contribution summary | Status |
|---|---|---|---|
| https://github.com/repowise-dev/repowise (8,065 stars, checked 2026-10-31) | https://github.com/repowise-dev/repowise/pull/5019 | CLI: `decision add` now shows the missing required flags with a one-line command example instead of prompt text when it runs non-interactively, with a test (closes #5002) | Merged 2026-10-31 into `main`, merge commit [9a51b43](https://github.com/repowise-dev/repowise/commit/9a51b43db2711f4a28352fe9d3023e58f33cab9c) |

## AI use and review

I used Claude and Claude Code to plan the pivot, document the API, and implement the backend, frontend, and tests in scoped work orders. I used Codex to refine the UI, investigate issues I reported, and update the tests. My product decisions included practice across several negotiation types, branching from a past round, and using per-term feedback based on the stored offers.

I ran the test suites and checked the app in my browser. I asked several LLMs to review edge cases and set up a review agent for an additional pass. When I found an issue, I asked Codex to fix it.

The earlier critical-thinking app is preserved at [`agora-final`](https://github.com/EASS-PART-A-2026-X/agora-mind/tree/agora-final).

### EX3 AI-use note

Engineering record for the author’s review. Codex assisted with batch
reads, deterministic practice and coach responses, evaluation cases,
the PostHog dashboard, demo deployment, recovery checks and browser tests.
The local model deadline failures are recorded above. Live PostHog delivery
and human review of feedback labels remain unverified. The author’s own
account of decisions, corrections and independent checks is pending.
