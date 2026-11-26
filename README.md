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
| Frontend pytest | 210 |
| Playwright with Chromium | 4 |
| **Total** | **838** |

Run from the repository root:

```bash
(cd backend && uv run python -m pytest)
(cd frontend && uv run python -m pytest)
(cd frontend && uv run python -m playwright install chromium)
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml up --build -d --wait
(cd frontend && uv run python -m pytest e2e --base-url http://localhost:8601)
docker compose -p agora-e2e down -v
```

The browser suite runs against an isolated stack and a temporary in-memory database. It covers the negotiation round trip, avatar selection, color modes, and the mobile editor.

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
| Talking points | Add, edit, and delete through the preparation or practice view. |
| Practice attempts | Start in the room, send messages, branch from a round, or close with **Accept this offer** or **Walk away**. Review via **Practice history** and delete via the outcome screen. |
| Setup drafts | Start or resume a draft from the home screen or sidebar and discard it from the setup screen. |
| Profile | Open the profile menu to edit the display name or choose one of the two built-in avatars. |

The server records each round and protects past attempts from changes to practice settings. A deal accepts the latest offer as saved. The simulated counterpart’s limit becomes visible in the outcome after closing an attempt. The [API contract](CLAUDE.md#backend-contract) documents the endpoints and validation rules.

## Image and design credits

- **Codex with OpenAI ImageGen** created the [sunset](frontend/static/backgrounds/olive-hills.webp) and [moonlit sanctuary](frontend/static/backgrounds/moonlit-sanctuary.webp) illustrations, the [day](frontend/static/illustrations/practice-desk.webp) and [rainy-day](frontend/static/illustrations/practice-desk-rain.webp) desk images, and the two [profile portraits](frontend/static/avatars/). The supplied reference images guided the art direction and the day desk composition.
- **Codex** drew the SVG Agora Mind identity based on the supplied logo reference. Download the [light](frontend/static/branding/logo-light.svg), [dark](frontend/static/branding/logo-dark.svg), or [compact](frontend/static/branding/logo-compact.svg) wordmark, or browse the [symbols and favicon](frontend/static/branding/).
- The [practice entry illustration](frontend/static/illustrations/practice-entry.webp) and [coach icon](frontend/static/avatars/coach.png) come from earlier project revisions. The repository history records when these files were added. It does not record their original image sources.

## Open-source contributions

| Student name and GitHub handle | Official repository | License URL | Star count and date checked | PR URL | Contribution summary | Merge evidence |
|---|---|---|---|---|---|---|
| Roni (@r0nik123) | https://github.com/JuliaLang/julia | https://github.com/JuliaLang/julia/blob/master/LICENSE.md | 49,230 (checked 2026-10-31) | https://github.com/JuliaLang/julia/pull/64497 | Docs: clarified that the Bézout coefficient bounds in the `gcdx` docstring use non-strict inequalities when \|a\| or \|b\| equals the gcd (fixes #64141) | Merged 2026-10-30 into `master`, merge commit [f78c708](https://github.com/JuliaLang/julia/commit/f78c708381df6e92e73c88446477ebe7a33ef123) |
| Roni (@r0nik123) | https://github.com/lima-vm/lima | https://github.com/lima-vm/lima/blob/master/LICENSE | 22,249 (checked 2026-11-04, the day the PR was opened) | https://github.com/lima-vm/lima/pull/5739 | Docs: corrected the krunkit page's required macOS version from "Ventura or later" to "macOS 14 or later", matching the page's requirements table and upstream krunkit (fixes #5713) | Merged 2026-11-06 into `master`, merge commit [b6a7f77](https://github.com/lima-vm/lima/commit/b6a7f7779db59efe705ff8f298c99b1dc886b1f2) |
| Roni (@r0nik123) | https://github.com/a2ui-project/a2ui | https://github.com/a2ui-project/a2ui/blob/main/LICENSE | 17,331 (checked 2026-11-14) | https://github.com/a2ui-project/a2ui/pull/4199 | Docs: added a "Parse JSON-only model output" section to the agent integration guide showing how to pass `wrapped: false` to `parseResponse` / `openStream` with `DirectJsonFormatFactory`, with TypeScript, Python and Dart examples (related to #3519) | Approved by a maintainer after [checking the examples against the TypeScript, Python and Dart code](https://github.com/a2ui-project/a2ui/pull/4199#issuecomment-6864474918), merged 2026-11-13 into `main`, merge commit [ff37bb7](https://github.com/a2ui-project/a2ui/commit/ff37bb75d3ef936d05c1619ee32a7c40200dd03f) |
| Roni (@r0nik123) | https://github.com/unoplatform/uno | https://github.com/unoplatform/uno/blob/master/License.md | 10,107 (checked 2026-11-07, the day the PR was opened) | https://github.com/unoplatform/uno/pull/26203 | CI: the `master-sync` workflow no longer exits early when the sync branch is up to date but has no open PR, so the PR-creation step still runs (closes #26183) | Open, awaiting review (opened 2026-11-07) |

### Other contributions (not counted toward the requirement)

| Repository | PR URL | Contribution summary | Status |
|---|---|---|---|
| https://github.com/repowise-dev/repowise (8,065 stars, checked 2026-10-31) | https://github.com/repowise-dev/repowise/pull/5019 | CLI: `decision add` now shows the missing required flags with a one-line command example instead of prompt text when it runs non-interactively, with a test (closes #5002) | Merged 2026-10-31 into `main`, merge commit [9a51b43](https://github.com/repowise-dev/repowise/commit/9a51b43db2711f4a28352fe9d3023e58f33cab9c) |

## AI use and review

I used Claude and Claude Code to plan the pivot, document the API, and implement the backend, frontend, and tests in scoped work orders. I used Codex to refine the UI, investigate issues I reported, and update the tests. My product decisions included practice across several negotiation types, branching from a past round, and using per-term feedback based on the stored offers.

I ran the test suites and checked the app in my browser. I asked several LLMs to review edge cases and set up a review agent for an additional pass. When I found an issue, I asked Codex to fix it.

The earlier critical-thinking app is preserved at [`socratic-final`](https://github.com/EASS-PART-A-2026-X/agora-mind/tree/socratic-final).
