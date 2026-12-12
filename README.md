# Agora Mind

**Confidence starts with a conversation**

Agora Mind is a negotiation practice app. Rehearse a salary discussion, purchase, or freelance quote before the real conversation.

1. **Prepare.** Choose a scenario or create your own. Set a target, the least you would accept, and talking points.
2. **Practise.** Negotiate with an AI counterpart for up to ten rounds. Branch from an earlier round to try a different answer while keeping the original conversation.
3. **Review.** Compare the result with your targets and limits, and ask the AI coach for a round-by-round review.

The backend decides every offer and keeps every rule; the AI service only writes the counterpart's words and the coach's feedback. When the AI service is down, the counterpart's replies are scripted and the app keeps working.

## Architecture

```mermaid
flowchart LR
    User((User)) -->|HTTPS / HTTP| UI[Streamlit frontend :8501]
    UI -->|HTTP via api.py| API[FastAPI backend :8000]
    API --> DB[(SQLite on the backend-data volume)]
    API -->|HTTP, Compose network only| AI[ai-service: FastAPI + Pydantic AI :8001]
    AI -->|optional| LLM[Model provider]
```

| Service | Owns | Writes data? |
|---|---|---|
| frontend | The screens. It reaches data only through the backend's API (`frontend/api.py`). | No |
| backend | Every rule and all the data: scenarios, offers, hidden limits, verdicts, the feedback it stored. | Yes, the only one (SQLite) |
| ai-service | The counterpart's words (`POST /reply`) and the coach's review (`POST /feedback`). It is not published on any port. | No, it stores nothing |

What the model proposes and what code enforces:

| The model proposes | Code enforces |
|---|---|
| The counterpart's sentences for a round | The offer itself: `scripted_offer` in the backend, which the model only states. The ai-service validator rejects invented numbers, forbidden words ("limit", "hidden", "maximum", "ceiling"), more than 2 sentences, and a missing final line. Up to 2 retries, then the backend uses the scripted reply. |
| The tactic per round, strengths, misses, next step | The round numbers must match the try. Every number must come from the transcript or be a count from 0 to 10. The backend validates the body again against its own copy of the contract before storing it. |
| Nothing about the outcome | The hidden limits, the verdicts, `above_floor`, "best" and the readiness steps are computed in the backend. The hidden limit is never sent to the AI service. |

Each service has its own Dockerfile and runs as a non-root user. Compose starts ai-service, then the backend once ai-service is healthy, then the frontend once the backend is healthy.

<details>
<summary>Desktop and mobile screenshots</summary>

![Desktop overview at 1440px in light mode](docs/screenshots/desktop-overview.jpg)

![Mobile overview at 390px in dark mode](docs/screenshots/mobile-overview.jpg)

</details>

## Runbook

### Setup

Docker Desktop or Docker Engine with Compose v2. For tests without Docker:
[uv](https://docs.astral.sh/uv/getting-started/installation/). No `.env` is
needed: without one, the AI service uses its deterministic offline models (no
key, no network, no cost).

```bash
git clone https://github.com/EASS-PART-A-2026-X/agora-mind.git
cd agora-mind
cp .env.example .env    # optional: only for a real model or analytics
```

### Run

```bash
docker compose up --build -d --wait
```

Open the [app](http://localhost:8501) or the [API docs](http://localhost:8000/docs). The first run adds three example negotiations. Only the backend and the frontend are published, on `127.0.0.1`; ai-service is reachable only from the backend.

`docker compose down` stops the services and keeps the database. Compose uses the legacy project name `socratic-mind`, so the volume `socratic-mind_backend-data` keeps negotiations from before the rebrand.

<details>
<summary>Run without Docker</summary>

Start each service in its own terminal:

```bash
cd ai-service && uv run fastapi dev --port 8001
cd backend && AI_SERVICE_URL=http://localhost:8001 uv run uvicorn app.main:app --reload
cd frontend && uv run streamlit run streamlit_app.py
```

The frontend reads `BACKEND_URL` (default `http://localhost:8000`). The backend reads `DATABASE_URL` (default SQLite at `backend/data/app.db`) and `AI_SERVICE_URL` (empty: no AI calls, scripted replies only, and feedback answers 503).

</details>

### Test

| Suite | Folder | Command | Passed |
|---|---|---|---:|
| Backend | `backend/` | `uv run pytest` | 712 |
| AI service | `ai-service/` | `uv run pytest` | 119 |
| Frontend | `frontend/` | `uv run pytest` | 258 |
| Browser (Chromium) | `frontend/` | `uv run pytest e2e --base-url http://localhost:8601` | 5 |
| Evals (offline baseline) | `ai-service/` | `uv run python -m evals.run_evals reply --check` (and `feedback`) | gate 1.00 |
| Lint | each service | `uv run ruff check . && uv run ruff format --check .` | clean |

The browser test runs only against the e2e stack, which has its own ports and an in-memory database, so test data never reaches your negotiations:

```bash
(cd frontend && uv run playwright install chromium)
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml up --build -d --wait
(cd frontend && uv run pytest e2e --base-url http://localhost:8601)
docker compose -p agora-e2e down -v
```

`scripts/clean-checkout.sh` does what a grader does: a fresh copy with no `.env`, the whole stack on its own ports (`-p agora-clean`), the health checks, one round answered by the AI service (`scripts/smoke-round.sh`), and every service's tests. `--working-tree` tests the files before they are committed. CI (`.github/workflows/ci.yml`) runs lint, tests and the offline evals per service, the Compose stack from a clean checkout, and an advisory `uv audit`.

### Failure drills

Run on the e2e stack (never on your real data):

```bash
C="docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml"
$C up --build -d --wait
# In the app (http://localhost:8601): start a try and send a message.
$C stop ai-service
# Send another message: the reply is scripted, with the caption below.
# Close the try and press "Get feedback": the 503 sentence below.
$C start ai-service
# The next message is the AI's again (no caption); "Get feedback" works.
$C down -v
```

Observed on 4 December 2026 (offline models): round 1 `reply_source` "ai"; with ai-service stopped, round 2 "scripted" after 0.6 s; after `start`, round 3 "ai". `POST /attempts/{id}/feedback` with ai-service stopped: 503 "AI service unavailable" after 1.7 s (3 tries); after `start`: 201 with the review.

| Failure | Status inside | What the user sees (exact) | The one layer that retries |
|---|---|---|---|
| ai-service down or unreachable (refused, DNS) | backend → ai-service: connection error | Reply: "The AI counterpart is offline, so this reply is scripted." Feedback: "AI service is unavailable, try again in a minute." | Backend client: `/reply` once after 0.5 s; `/feedback` up to 3 tries (0.5 s, 1 s) |
| Model too slow | ai-service 504 "AI model timed out" | Reply: the scripted caption. Feedback: "AI service is unavailable, try again in a minute." | Backend client, `/feedback` only (504 is retried) |
| Budget used up (usage limit or `AI_DAILY_REQUEST_LIMIT`) | ai-service 429 "AI budget exceeded" | Reply: the scripted caption. Feedback: "AI service is unavailable, try again in a minute." | None |
| Model output breaks the rules | Agent retries, then ai-service 502 "AI returned invalid output" | Reply: the scripted caption. Feedback: "The coach's answer couldn't be used. Press Get feedback to try again." | Pydantic AI agent (`retries=2`, with the validator's reason) |
| Wrong key or provider error | ai-service 500 "AI model misconfigured" / "AI provider failed" | Reply: the scripted caption. Feedback: "AI service is unavailable, try again in a minute." | None |
| Backend down | frontend → backend: connection refused | "Can't reach the backend at <BACKEND_URL>. Start it, then reload this page." | None (the frontend never retries) |
| Reply lost after sending | frontend timeout (30 s round, 100 s feedback) | "Your message may have been saved. Reload the page to check before sending it again." | None |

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
check() { docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f "$override" "$@"; }
check up --build -d --wait
```

1. Create a synthetic scenario at [port 8601](http://localhost:8601), open it, and record its ID from the URL. Save the API response from `GET http://localhost:8100/scenarios/<id>`.
2. Run `check stop backend` and reload to see the error. Run `check up -d --wait backend`, then reload to verify recovery.
3. Record the backend ID with `check ps -q backend` and its mounts with `docker inspect`. Run `check up -d --force-recreate --no-deps --wait backend`. Check the new ID and inspect its mounts to confirm the same named volume. Reload the scenario and compare the API response.
4. Run `check down -v` to remove the isolated containers and test volume, then remove the temporary override with `rm "$override"`.

</details>

### Real-model run

1. In `.env` (git-ignored, never committed): `AI_MODEL=google:<model-id>`, `GOOGLE_API_KEY=…`, and `AI_DAILY_REQUEST_LIMIT=200`. Use `google:`; `google-gla:` is rejected by pydantic-ai 2.x.
2. `docker compose up -d --wait` (Compose passes `.env` to ai-service only; the backend and frontend get only the PostHog variables).
3. Check `docker compose exec backend python -c "import urllib.request; print(urllib.request.urlopen('http://ai-service:8001/health').read())"` shows the model name.
4. Send a message: no "scripted" caption. Get feedback on a closed try: the review names the model in its stored `model` field.
5. Evals against the same model: `cd ai-service && uv run --env-file ../.env python -m evals.run_evals reply` (and `feedback`), then add a row to the table below.

The Gemini API's free quota is an "unpaid service": Google may use prompts to improve its products. Only synthetic practice data is sent; don't type real personal data into a deployment that uses it.

### Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Every reply has "The AI counterpart is offline, so this reply is scripted." | ai-service is down or failing. `docker compose ps` and `docker compose logs ai-service` (usage counts and statuses only, never user text). |
| "Get feedback" says "AI service is unavailable…" | The same, or the daily cap is used up (resets at 00:00 UTC or on restart). |
| ai-service logs "AI model misconfigured" | The key in `.env` is wrong or missing for the `AI_MODEL` provider. |
| A port is already in use | Another stack runs on 8000/8501 (or 8100/8601 for e2e). `docker compose ls`, then stop it. |
| The browser test refuses to run | It runs only with `--base-url http://localhost:8601` (the e2e stack). |

### Restart, reset, rollback, restore

| Action | What it does to the data | Command |
|---|---|---|
| Restart | Nothing: same containers, same volume | `docker compose restart` (one service: `docker compose restart ai-service`) |
| Reset | **Deletes every negotiation**: removes the volume, then starts with the 3 examples | `docker compose down -v && docker compose up -d --wait` |
| Rollback | Runs older code on the same volume. New tables and columns stay and are ignored; for a clean rollback, restore the backup taken before the upgrade | `scripts/backup-db.sh` before upgrading; `git checkout <tag>` then `docker compose up --build -d --wait` |
| Backup | Copies the SQLite file out of the volume, consistent while the app runs (Python's `sqlite3` backup API) | `scripts/backup-db.sh` → `backups/app-<time>.db` (git-ignored) |
| Restore | Replaces the database with a backup (asks first; stops the frontend meanwhile) | `scripts/backup-db.sh --restore backups/app-<time>.db` |

Verified on 4 December 2026 on the e2e stack with a temporary named volume: a backup with 4 negotiations, one deleted, then a restore brought it back. The file kept its non-root owner. The test volume and the backup were removed afterwards.

## Analytics

Product analytics use PostHog and are off unless `POSTHOG_API_KEY` is set in
the git-ignored `.env` (`POSTHOG_HOST` defaults to the EU cloud,
`https://eu.i.posthog.com`; it must match the project's region). Tests, CI and
the e2e stack never send anything: the key is empty there.

| Collected | Never collected |
|---|---|
| Screen views: `overview`, `setup`, `room`, `practice`, `outcome` | Titles, messages, arguments, counterpart names, labels |
| `scenario_created` (kind, number of items, difficulty), `scenario_copied` | The display name, the avatar or any profile data |
| `attempt_started`, `round_sent` (round number, AI or scripted reply), `attempt_forked` | Numbers you typed (now, floor, target) or the offers |
| `attempt_closed` (deal or not, rounds used, the verdict per item) | IP-based location (GeoIP is off) |
| `feedback_requested` (ok, unavailable or invalid) | |

Each browser session gets a random anonymous id (32 hex characters), sent to
the backend as `X-Analytics-Id`. Known limitation: the id lives in the
Streamlit session, so a page reload starts a new session and counts as a new
visitor.

## Evaluation results (EX3)

The AI service's two agents are scored with Pydantic Evals (Lecture 9) on
synthetic cases in `ai-service/evals/`: 10 for `/reply`, 8 for `/feedback`.
Each case runs 3 times (`max_concurrency` 2) through the same agent,
validator and usage limits as the endpoint. A run that ends in an error counts
as failed on every evaluator. The held-out cases (3 for `/reply`, 2 for
`/feedback`) are never used while tuning a prompt. The expected tactics in
`feedback_cases.yaml` are drafts until each case says `reviewed: true`.

```bash
cd ai-service
uv run python -m evals.run_evals reply        # offline baseline (AI_MODEL unset)
uv run python -m evals.run_evals feedback
uv run --env-file ../.env python -m evals.run_evals reply      # real model from .env
uv run --env-file ../.env python -m evals.run_evals feedback
```

| Date (UTC) | Suite | AI_MODEL | Settings | NoForbiddenWords | NoInventedNumbers | SentenceCountAtMost2 | EndsWithFinalLineWhenFinal | RoundCoverage | TacticAccuracy | Errors | Requests / tokens per case |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-04 | reply | offline (deterministic) | repeat 3, limits 3 requests / 6,000 tokens | 1.00 | 1.00 | 1.00 | 1.00 | — | — | 0 of 30 | 1.00 / 135 |
| 2026-12-04 | feedback | offline (deterministic) | repeat 3, limits 3 requests / 20,000 tokens | — | 1.00 | — | — | 1.00 | 0.90 (labels not reviewed yet) | 0 of 24 | 1.00 / 313 |
| _not run yet_ | reply | _the exact AI_MODEL_ | | | | | | | | | |
| _not run yet_ | feedback | _the exact AI_MODEL_ | | | | | | | | | |

Tags: NoForbiddenWords, NoInventedNumbers and TacticAccuracy are
domain-quality; SentenceCountAtMost2 and RoundCoverage are schema;
EndsWithFinalLineWhenFinal is control-flow. CI runs both suites offline with
`--check`, which fails if any rule evaluator averages below 1.0; TacticAccuracy
is printed, never a gate. The offline coach labels tactics with fixed keyword
rules (listed in `ai-service/app/offline.py`), so its 0.90 is the score a real
model has to beat. Every real-model attempt gets its own row, including failed
ones. These are small synthetic sets: they compare models on this task, not in
general.

## Security review

| Asset | Entry point | Control (file:line) |
|---|---|---|
| Model provider key | `.env` | Git-ignored ([.gitignore:18](.gitignore#L18), [.gitignore:35](.gitignore#L35)); Compose reads it only for ai-service ([compose.yaml:13](compose.yaml#L13)); the clean checkout fails if `.env` is committed ([scripts/clean-checkout.sh:67](scripts/clean-checkout.sh#L67)) |
| Hidden limits (the game's secret) | `/reply` and `/feedback` requests | The request is built from plain values with no limit ([backend/app/routers/attempts.py:200](backend/app/routers/attempts.py#L200), [backend/app/routers/feedback.py:76](backend/app/routers/feedback.py#L76)); the API shows it only in `/outcome` ([backend/app/models.py:668](backend/app/models.py#L668)) |
| Counterpart and coach output | Prompt injection in user messages | The rules live in code, not the prompt ([ai-service/app/rules.py:43](ai-service/app/rules.py#L43), [ai-service/app/rules.py:107](ai-service/app/rules.py#L107)); user text is marked as data ([ai-service/app/reply_agent.py:66](ai-service/app/reply_agent.py#L66), [ai-service/app/feedback_agent.py:31](ai-service/app/feedback_agent.py#L31)) |
| The backend's data | AI service responses | Validated against the backend's own models and round numbers ([backend/app/ai_client.py:57](backend/app/ai_client.py#L57), [backend/app/ai_client.py:176](backend/app/ai_client.py#L176)) |
| AI spending | Every agent run | `UsageLimits` ([ai-service/app/reply_agent.py:18](ai-service/app/reply_agent.py#L18), [ai-service/app/feedback_agent.py:18](ai-service/app/feedback_agent.py#L18)) and the daily cap ([ai-service/app/main.py:40](ai-service/app/main.py#L40)) |
| ai-service | Network | No published port ([compose.yaml:10](compose.yaml#L10)); bodies reject unknown fields ([ai-service/app/schemas.py:18](ai-service/app/schemas.py#L18)); errors are fixed sentences, never `str(exc)` ([ai-service/app/main.py:5](ai-service/app/main.py#L5)) |
| Backend and frontend | Network | Published on `127.0.0.1` only ([compose.yaml:41](compose.yaml#L41)) |
| Containers | A compromised process | Non-root uid 10001 ([backend/Dockerfile:26](backend/Dockerfile#L26), [ai-service/Dockerfile:23](ai-service/Dockerfile#L23), [frontend/Dockerfile:30](frontend/Dockerfile#L30)); `cap_drop: [ALL]` and `no-new-privileges` ([compose.yaml:28](compose.yaml#L28)) |
| The page | User and model text shown in Markdown | Escaped by `plain()` ([frontend/streamlit_app.py:581](frontend/streamlit_app.py#L581)); never inside HTML |
| Analytics | `X-Analytics-Id` header | Only 32 hex characters become the id ([backend/app/analytics.py:66](backend/app/analytics.py#L66)); only ids, enums and counts are sent |
| CI | Workflow | Read-only token ([.github/workflows/ci.yml:12](.github/workflows/ci.yml#L12)); actions pinned by commit SHA ([.github/workflows/ci.yml:36](.github/workflows/ci.yml#L36)) |

`uv audit` (4 December 2026): no known vulnerabilities in any service after upgrading `opentelemetry-api` to 1.45.2 in the backend lock (GHSA-mf5v-w3w3-f6cg, fixed in 1.45.2). No ignore rows.

| ID | Package | Reason | Date |
|---|---|---|---|
| — | — | No ignored advisories | 2026-12-04 |

## Deployment

Not deployed yet. The proposal and runbook are in [docs/deployment-proposal.md](docs/deployment-proposal.md): Azure for Students (no credit card), the three services with Compose, only the frontend reachable through Caddy with HTTPS and a password, and images built by GitHub Actions.

- Live URL: _to be added_
- Access: the site will be password-protected (Caddy `basic_auth`); the lecturer gets the user name and password in a private message, never in the repository.

## Evidence record

| Field | Value |
|---|---|
| Repository | https://github.com/EASS-PART-A-2026-X/agora-mind |
| Revision | _the commit SHA of the release tag (to be filled in after commit)_ |
| Environment | macOS, Docker 29.7.2, Compose 5.5.1, uv 0.13.6, Python 3.14, Chromium (Playwright) |
| Check | `scripts/clean-checkout.sh`, the test suites above, the failure drills, the offline evals, backup and restore |
| Expected | All suites pass; a round is answered by the AI service; with ai-service stopped, replies are scripted and feedback is 503; recovery after `start` |
| Observed | As expected on 4 December 2026 (see the drills and evals sections) |
| Limits | Synthetic data only; offline (deterministic) models unless a real-model row says otherwise; one machine |

## Known limitations

- One user per installation: there are no accounts, so everyone who can open the app sees the same negotiations.
- The offers follow a scripted schedule by design; the AI changes the words, not the numbers.
- The offline coach labels tactics with keyword rules (TacticAccuracy 0.90 on the drafted cases, which still need human review).
- Analytics count a page reload as a new visitor (the id lives in the Streamlit session).
- A real model's free tier may use prompts for training; only synthetic data should be used with it.

## Project structure

| Path | Purpose |
|---|---|
| [`backend/app/`](backend/app/) | FastAPI, SQLite persistence, scripted offers, outcomes, the AI client, feedback, analytics |
| [`ai-service/app/`](ai-service/app/) | The `/reply` and `/feedback` agents, their validators and the offline models |
| [`ai-service/evals/`](ai-service/evals/) | Eval cases and the runner |
| [`frontend/streamlit_app.py`](frontend/streamlit_app.py) | Streamlit setup, practice chat, history, results and coach feedback |
| [`frontend/api.py`](frontend/api.py) | HTTP client and analytics used by the frontend |
| [`compose.yaml`](compose.yaml) | The three-service stack |
| [`compose.e2e.yaml`](compose.e2e.yaml) | Isolated stack for browser tests (offline models, no analytics) |
| [`scripts/`](scripts/) | Clean checkout, smoke round, database backup and restore |
| [`CLAUDE.md`](CLAUDE.md) | API, AI service and UI contracts |
| [`proposal.md`](proposal.md) | Course project proposal |

### Where to find CRUD

| Resource | Where to try it |
|---|---|
| Negotiations | Create through **New negotiation**, open from the sidebar, edit in the room, or delete after confirming. Use **Make an editable copy** to change practice settings once a try exists. |
| Talking points | Add, edit, and remove after confirmation through the preparation or practice view. |
| Practice attempts | Start in the room, send messages, branch from a round, or close with **Accept this offer** or **Walk away**. Review via **Practice history** and delete from the outcome screen after confirmation. |
| Setup drafts | Start or resume a draft from the home screen or sidebar and discard it from the setup screen. |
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

_Link to be added._

## Individual understanding note

_To be written by Roni._

## Visual assets and credits

| Files | Source and changes |
|---|---|
| [olive-hills.webp](frontend/static/backgrounds/olive-hills.webp), [moonlit-sanctuary.webp](frontend/static/backgrounds/moonlit-sanctuary.webp) | AI-generated by Codex using OpenAI ImageGen with the supplied art direction. Resized and encoded as WebP. |
| [practice-desk.webp](frontend/static/illustrations/practice-desk.webp), [practice-desk-rain.webp](frontend/static/illustrations/practice-desk-rain.webp) | Roni says ChatGPT generated the original light-mode desk reference. Codex used OpenAI ImageGen to rework that reference and create the rainy dark-mode scene. Both files were resized and encoded as WebP. |
| [avatar-man.webp](frontend/static/avatars/avatar-man.webp), [avatar-woman.webp](frontend/static/avatars/avatar-woman.webp) | AI-generated by Codex using OpenAI ImageGen, then cropped and encoded as WebP. |
| [logo-light.svg](frontend/static/branding/logo-light.svg), [logo-dark.svg](frontend/static/branding/logo-dark.svg), [logo-compact.svg](frontend/static/branding/logo-compact.svg), [mark.svg](frontend/static/branding/mark.svg), [mark-dark.svg](frontend/static/branding/mark-dark.svg), [favicon.svg](frontend/static/branding/favicon.svg) | SVGs drawn by Codex using the supplied Agora Mind logo reference. |
| [practice-entry.webp](frontend/static/illustrations/practice-entry.webp) | Codex generated this handshake illustration for Agora Mind using OpenAI ImageGen from a text prompt. Resized and encoded as WebP. |
| [coach.png](frontend/static/avatars/coach.png) | Codex drew the speech-bubble icon for Agora Mind. |
| [Desktop](docs/screenshots/desktop-overview.jpg) and [mobile](docs/screenshots/mobile-overview.jpg) screenshots | Captured by Codex in Chromium from the running app with synthetic data. |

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

The earlier critical-thinking app is preserved at [`socratic-final`](https://github.com/EASS-PART-A-2026-X/agora-mind/tree/socratic-final).

### EX3 AI-use note

_To be written by Roni._
