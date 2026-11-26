# Agora Mind

**Confidence starts with a conversation**

Agora Mind is a negotiation practice app. Rehearse a salary discussion, purchase, or freelance quote before the real conversation.

1. **Prepare.** Choose a scenario or create your own. Set a target, the least you would accept, and talking points.
2. **Practise.** Negotiate with a simulated counterpart for up to ten rounds. Branch from an earlier round to try a different answer while keeping the original conversation.
3. **Review.** Compare the result with your targets and limits. Use **Practice history** to revisit saved conversations, offers, and summaries.

The current counterpart follows a scripted offer schedule. The FastAPI backend computes every outcome from stored offers and terms.

## Run locally

Start Docker Desktop or Docker Engine with Compose v2, then run:

```bash
git clone https://github.com/EASS-PART-A-2026-X/agora-mind.git
cd agora-mind
docker compose up --build -d --wait
```

Open the [app](http://localhost:8501) or the [API docs](http://localhost:8000/docs). The first run adds three example negotiations.

`docker compose down` stops the services and keeps the database. Compose uses the legacy volume `socratic-mind_backend-data` to preserve existing negotiations after the rebrand.

<details>
<summary>Run without Docker</summary>

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and stop the Compose stack if it is running. Start each service in its own terminal.

```bash
cd backend
uv run python -m uvicorn app.main:app --reload
```

```bash
cd frontend
uv run python -m streamlit run streamlit_app.py
```

The frontend reads `BACKEND_URL`, which defaults to `http://localhost:8000`. The backend reads `DATABASE_URL` and defaults to SQLite at `backend/data/app.db` when started locally.

</details>

## Tests

| Suite | Passed |
|---|---:|
| Backend pytest | 624 |
| Frontend pytest | 213 |
| Playwright with Chromium | 4 |
| **Total** | **841** |

Run from the repository root:

```bash
(cd backend && uv run python -m pytest)
(cd frontend && uv run python -m pytest)
(cd frontend && uv run python -m playwright install chromium)
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml up --build -d --wait
(cd frontend && uv run python -m pytest e2e --base-url http://localhost:8601)
docker compose -p agora-e2e down -v
```

The browser suite uses a temporary in-memory database and covers the negotiation round trip, deletion with confirmation, avatar selection, color modes, and the mobile editor.

### Docker recovery and persistence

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

## Architecture

```mermaid
flowchart LR
    Browser -->|HTTP| UI[Streamlit frontend]
    UI -->|HTTP via api.py| API[FastAPI backend]
    API --> DB[(SQLite named volume)]
```

Each service has its own Dockerfile. Compose starts the frontend once the backend is healthy. The backend owns SQLite and computes offers and outcomes.

<details>
<summary>Desktop and mobile screenshots</summary>

![Desktop overview at 1440px in light mode](docs/screenshots/desktop-overview.jpg)

![Mobile overview at 390px in dark mode](docs/screenshots/mobile-overview.jpg)

</details>

## Project structure

| Path | Purpose |
|---|---|
| [`backend/app/`](backend/app/) | FastAPI, SQLite persistence, scripted offers, and outcome calculations |
| [`frontend/streamlit_app.py`](frontend/streamlit_app.py) | Streamlit setup, practice chat, history, and results |
| [`frontend/api.py`](frontend/api.py) | HTTP client used by the frontend |
| [`compose.yaml`](compose.yaml) | Local stack for both services |
| [`compose.e2e.yaml`](compose.e2e.yaml) | Isolated stack for browser tests |
| [`CLAUDE.md`](CLAUDE.md) | API and UI contracts |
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

### Known limitations

The simulation follows the configured difficulty and stored limits. A separate AI service and model evaluation are planned for EX3. The current storage is shared within one installation and intended for local use. Per-user data isolation and public deployment are planned.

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
