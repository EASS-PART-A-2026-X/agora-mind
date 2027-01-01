# Agora Mind

**Confidence starts with a conversation.**

[![CI](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/workflows/ci.yml?query=branch%3Amain)

Agora Mind is a place to rehearse a negotiation before the real one: a raise, a
purchase or a freelance quote. You talk to an AI counterpart that gives ground
only when your argument earns it. Afterwards you see how far it would really
have gone.

[Live demo](https://agora-mind-capitan-ronik.vercel.app) ·
[Open-source contributions](#open-source-contributions) ·
[Quick start](#quick-start) ·
[Tests](#tests) ·
[Course evidence](#course-evidence)

![Agora Mind home page](docs/screenshots/react-home-desktop.png)

## How it works

1. **Prepare.** Pick an example or describe your own negotiation. For each term,
   set where things stand now, your target and the least you would accept.
2. **Practise.** Negotiate for 3, 5 or 10 rounds on Easy, Medium or Hard. Go
   back to any round and try a different answer. The original try stays as it was.
3. **Review.** See what you agreed, how much you left on the table, and a
   round-by-round review from an AI coach.

**How it works** in the app plays a short video walkthrough. The live demo is one
shared space with no login, so use made-up details. It runs from the author's
computer and may be offline at times.

## Open-source contributions

Four pull requests by Roni ([@r0nik123](https://github.com/r0nik123)), each merged
into the main branch of a public project.

| Project | License | Stars when opened | Pull request | Contribution | Merged | Merge commit |
|---|---|---:|---|---|---|---|
| [JuliaLang/julia](https://github.com/JuliaLang/julia) | [License](https://github.com/JuliaLang/julia/blob/master/LICENSE.md) | At least 49,155 | [#64497](https://github.com/JuliaLang/julia/pull/64497) | Corrected the coefficient bounds in the `gcdx` documentation | 2026-10-30 | [f78c708](https://github.com/JuliaLang/julia/commit/f78c708381df6e92e73c88446477ebe7a33ef123) |
| [lima-vm/lima](https://github.com/lima-vm/lima) | [License](https://github.com/lima-vm/lima/blob/master/LICENSE) | 22,249 | [#5739](https://github.com/lima-vm/lima/pull/5739) | Corrected the macOS version required by the krunkit driver | 2026-11-06 | [b6a7f77](https://github.com/lima-vm/lima/commit/b6a7f7779db59efe705ff8f298c99b1dc886b1f2) |
| [a2ui-project/a2ui](https://github.com/a2ui-project/a2ui) | [License](https://github.com/a2ui-project/a2ui/blob/main/LICENSE) | At least 16,983 | [#4199](https://github.com/a2ui-project/a2ui/pull/4199) | Added a guide to parsing JSON-only model output, with TypeScript, Python and Dart examples | 2026-11-13 | [ff37bb7](https://github.com/a2ui-project/a2ui/commit/ff37bb75d3ef936d05c1619ee32a7c40200dd03f) |
| [unoplatform/uno](https://github.com/unoplatform/uno) | [License](https://github.com/unoplatform/uno/blob/master/License.md) | 10,107 | [#26203](https://github.com/unoplatform/uno/pull/26203) | Fixed a CI workflow that stopped before opening its sync pull request | 2026-12-19 | [72763e5](https://github.com/unoplatform/uno/commit/72763e554ff66677b21faca03a20cb4b6dc2837a) |

Star counts were checked on 4 November 2026 for lima, 7 November for uno, and
26 November for julia and a2ui. Another merged pull request, not counted toward
the requirement, is
[repowise-dev/repowise #5019](https://github.com/repowise-dev/repowise/pull/5019).

## Architecture

```mermaid
flowchart LR
    User((Browser)) --> React[React + TypeScript<br/>localhost:8503]
    User --> Streamlit[Streamlit<br/>localhost:8501]
    React -->|/api| Web[FastAPI web gateway]
    Web --> Backend[FastAPI backend<br/>localhost:8000]
    Streamlit --> Backend
    Backend --> DB[(SQLite<br/>backend-data volume)]
    Backend -->|assess, reply, feedback| AI[AI service<br/>FastAPI + Pydantic AI]
    AI --> Bridge[Caddy model bridge]
    Bridge --> Gemma[Local Gemma<br/>Docker Model Runner]
    AI -. optional cloud providers .-> Cloud[Gemini / Groq]
```

| Service | Responsibility | Stores data |
|---|---|---|
| [`backend/`](backend/) | Negotiation rules and persistence: scenarios, arguments, attempts, offers, hidden limits, outcomes, feedback, profile and drafts | Yes, all application records |
| [`ai-service/`](ai-service/) | Writes replies, rates arguments, writes the coach's review. Not reachable from outside | No |
| [`frontend/`](frontend/) | The Streamlit interface built for the course | No |
| [`frontend-web/`](frontend-web/) | React interface with React Router and TanStack Query; uses same-origin `/api` requests | No |
| [`deploy/web/gateway.py`](deploy/web/gateway.py) | Serves the React build and forwards allowed API requests; enforces origin, body-size, write-rate and AI-concurrency limits | No application records |
| [`model-bridge.Caddyfile`](model-bridge.Caddyfile) | Exposes only the local model's chat-completion endpoint to the AI service | No |

[`compose.yaml`](compose.yaml) starts the three Python services. The quick
start adds the local-model bridge with `compose.model.yaml` and the React build
and gateway with `compose.web.yaml`. Both interfaces use the same backend and
database; neither opens SQLite. Only the backend calls the AI service.

**The model writes words; code decides numbers.** The AI service rates each
argument as strong, fair or weak. The backend then decides whether the offer
moves and by how much. The hidden limit is never sent to the model, and every
model answer is validated before it is saved.

Round 1 opens at the starting values. Later arguments that move the counterpart
earn two offer-ladder steps when rated strong and one when rated fair; weak
arguments earn none. The backend bounds every offer by its hidden limit and
reveals that limit only in the outcome after the try closes. A round's message,
reply and offers are saved together.

### Public demo deployment

```mermaid
flowchart LR
    Browser((Browser)) --> Vercel[React static site on Vercel]
    Vercel -->|/api| Function[Node API bridge<br/>Vercel function]
    Function --> Funnel[Tailscale Funnel]
    subgraph Mac[Author's Mac / agora-demo]
        Funnel --> Caddy[Public Caddy gateway]
        Caddy --> Web[React FastAPI gateway]
        Web --> Backend[FastAPI backend]
        Backend --> DB[(public-demo-data<br/>SQLite volume)]
        Backend --> AI[AI service]
        AI --> Models[Gemini, optional Groq,<br/>local Gemma fallback]
    end
    Watcher[Local route watcher] -. renews tunnel origin .-> Cache[Vercel Runtime Cache]
    Function -. reads tunnel origin .-> Cache
```

Vercel hosts the frontend and forwarding function. The backend, database and
AI service run on the Mac, so the demo needs that computer, Docker and its
internet connection. A local watcher renews the public tunnel address in the
function's regional cache. The public demo has its own data volume, separate
from the private installation and protected demo. See the
[deployment runbook](docs/vercel-local.md) for routing and recovery.

## Quick start

You need Docker with Compose v2 and
[Docker Model Runner](https://docs.docker.com/ai/model-runner/), which runs the
Gemma model locally. No account, key or `.env` file is needed.

```sh
git clone https://github.com/EASS-PART-A-2026-X/agora-mind.git
cd agora-mind
docker desktop enable model-runner
docker model pull ai/gemma3-qat:4B
docker compose -f compose.yaml -f compose.model.yaml -f compose.web.yaml up --build -d --wait
```

| Open | Address |
|---|---|
| React app | http://localhost:8503 |
| Streamlit app | http://localhost:8501 |
| API documentation | http://localhost:8000/docs |

The first start of an empty database adds ten example negotiations and their
talking points. To stop:

```sh
docker compose -f compose.yaml -f compose.model.yaml -f compose.web.yaml down
```

Your data stays in the `agora-mind_backend-data` volume; `down -v` deletes it.

To use Gemini, run without Docker, or back up your data, see the
[runbook](docs/runbook.md). It also explains how to keep data from before the
project was renamed from `socratic-mind`. Every setting is listed in
[`.env.example`](.env.example).

## Tests

The Python service tests need [uv](https://docs.astral.sh/uv/) and Python 3.14;
the React tests need Node 22.12+. They call no model and need no key. Run these
commands from the repository root:

| Suite | Command |
|---|---|
| Backend | `(cd backend && uv sync --locked && uv run pytest)` |
| AI service | `(cd ai-service && uv sync --locked && uv run pytest)` |
| Streamlit frontend | `(cd frontend && uv sync --locked && uv run pytest)` |
| React frontend and API bridge | `npm --prefix frontend-web ci && npm --prefix frontend-web test` |
| React gateway | `uv run --project ai-service python -m unittest discover -s deploy/web -v` |

Browser checks run only on the isolated `agora-e2e` stack with a tmpfs database:
backend `8100`, Streamlit `8601`, React `8603`. They delete their synthetic
records, and the stack must be removed afterwards. For Streamlit and the
recovery drill with local Gemma:

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml up --build -d --wait
(cd frontend && uv run playwright install chromium && uv run pytest e2e --base-url http://localhost:8601)
scripts/check-recovery.sh
docker compose -p agora-e2e down -v
```

The React verification script installs dependencies, runs unit checks, format
checks and a production build, starts the isolated stack with local Gemma,
runs Playwright, and tears down the stack and volumes even if a check fails:

```sh
frontend-web/scripts/verify.sh
```

Run it after the previous stack has been removed; it refuses an existing
`agora-e2e` project. The separate analytics rehearsal uses a memory-only event
sink and sends nothing to a live PostHog project:

```sh
frontend-web/scripts/verify-analytics.sh
```

The recovery check passes with the scripted answers and with local Gemma.

### CI/CD

| Workflow | Runs | Checks |
|---|---|---|
| [CI](.github/workflows/ci.yml) | Every pull request and push to `main` | Locked Python dependency installation, Ruff lint/format and pytest for backend, AI service and Streamlit; React format checks, unit tests and production build; clean-checkout Compose startup and health checks; advisory dependency audit |
| [Extended checks](.github/workflows/extended.yml) | Manually via Actions → Extended checks → Run workflow | Streamlit browser flow and service recovery; React browser and gateway checks; protected-demo security and bounded local load checks |

The Compose job waits for the Python and React jobs to pass. It validates the
Compose configuration and deployment settings, runs script unit tests, then
builds and starts the base three-service stack without a `.env` or model. Its
smoke checks verify backend, Streamlit and AI-service health; they do not claim
that live negotiation works without a model. The AI test job also verifies that
each evaluation suite refuses to produce a score without a configured model.

Extended browser jobs replace the model with the
[scripted CI service](deploy/ci/scripted_model.py), so they need no provider key
or model download. They use the isolated stack and always remove its volumes.
The dependency audit covers the three Python services and demo identity service;
it is advisory and does not block the other checks. Workflow permissions are
read-only, actions are pinned by commit, and newer runs cancel older runs on
the same ref.

Deployment is manual: neither workflow publishes the app. After reviewing and
verifying changes, the maintainer runs these commands from the repository root
with the private demo configuration already in place:

```sh
deploy/demo up
python3 deploy/vercel.py publish
python3 deploy/vercel.py status
```

The first command starts or updates the local demo; the publish helper deploys
the React build and API bridge to Vercel and starts route renewal. Vercel login
and server-only configuration are described in
[Public demo](docs/vercel-local.md#publish). Publishing the static site does not
move the backend or database to Vercel.

## Failure and recovery

If the backend reports that the AI service is unavailable (503), no round or
fork is saved, and your text stays ready to send again. Closing a try, viewing
past results and managing scenarios and arguments keep working.

| Stop or break | What the user sees | Recovery |
|---|---|---|
| AI service | "The AI counterpart is unavailable, so your message was not sent. Try again in a minute." | `docker compose start ai-service`, then send again |
| Backend | A message that the server can't be reached | Start it and reload. The data is in the volume |
| Model writes an invalid reply | A fixed, safe reply with the backend's own offer | None needed |
| Model returns an invalid argument rating | The round continues with a weak rating and no concession | None needed |
| Coach feedback is unavailable or invalid | An error; no replacement feedback is saved | Request feedback again |
| Connection lost after submitting a change | The change may have been saved | Reload and check before sending again |

The frontends and web proxies never automatically resend a mutation. The React
UI keeps an already loaded conversation visible through transient read failures
and offers a read-only reload.

With the isolated stack above running, `scripts/check-recovery.sh` stops the AI
service, checks that nothing was saved, and recovers. The
[runbook](docs/runbook.md) covers timeouts, restart, reset, restore, rollback and
troubleshooting.

## Evaluation results

`google:gemini-3.5-flash-lite` on synthetic cases, one run each, 28 December 2026:

| Suite | Cases | Errors | Rule checks | Agreement with draft labels | Median time |
|---|---:|---:|---|---|---:|
| Replies | 13 | 0 | All passed | | 1.04 s |
| Argument ratings | 37 | 0 | All passed | Strength 0.68, basis 0.73 | 0.72 s |
| Coach feedback | 10 | 0 | All passed | Tactic 0.89 | 1.58 s |

The rule checks cover invented numbers, forbidden words, prompt injection and
repeated arguments. No person has reviewed the labels yet, so agreement is not
the same as accuracy. Commands, limits and earlier results are in
[docs/evaluation.md](docs/evaluation.md).

## Security

- Model keys stay in ignored environment files or server secrets and reach only
  the AI service. The Vercel route-registration key stays in server processes;
  it is never included in the React bundle.
- User text is treated as data. A successful prompt injection could make the
  counterpart concede sooner, but never beyond its hidden limit.
- Containers run as a non-root user with no extra privileges, and local ports are
  open to this computer only.
- [Analytics](docs/analytics.md) are off by default. When enabled, React screen
  views and backend actions share a random in-memory session ID. The server
  sends counts and categories, never user text; no browser analytics SDK,
  cookies or session replay are used. Reloading starts a new React session.

The full review, with links to the code, is in [docs/security.md](docs/security.md).

## Course evidence

| Assignment | Requirement | Evidence |
|---|---|---|
| EX1 | CRUD API with validation | [Routers](backend/app/routers/), [models](backend/app/models.py), [tests](backend/tests/) |
| EX1 | Persistent data and a Dockerfile | [Persistence tests](backend/tests/test_persistence.py), [Dockerfile](backend/Dockerfile), [container replacement check](docs/runbook.md#persistence-check) |
| EX2 | Browser interface connected to the backend | [Streamlit app](frontend/streamlit_app.py), [HTTP client](frontend/api.py) |
| EX2 | Validation and error states, automated browser flow | [Frontend tests](frontend/tests/), [browser tests](frontend/e2e/) |
| EX3 | Three services with Pydantic AI | [Architecture](#architecture), [agents](ai-service/app/) |
| EX3 | Docker Compose from a clean checkout | [Quick start](#quick-start), [`compose.yaml`](compose.yaml) |
| EX3 | Failure tests and a runbook | [Failure and recovery](#failure-and-recovery), [runbook](docs/runbook.md) |
| EX3 | AI evaluation set and results | [Cases](ai-service/evals/), [results](docs/evaluation.md) |
| EX3 | Continuous integration | [CI/CD](#cicd). Recorded green run on `main`: [31 December 2026](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/runs/53004135841), commit `46df5c6`. [All runs](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/workflows/ci.yml?query=branch%3Amain) |
| EX3 | Three merged upstream pull requests | [Four merged](#open-source-contributions) |
| EX3 | Narrated product demo in English | Pending |
| EX3 | Individual understanding note | Pending |

The linked CI run is historical evidence for its recorded commit. The commands
above describe the current checks; test totals change as the suites grow.
The submitted versions of the first two assignments are tagged
`ex1_submitted` and `ex2-submitted`.

## AI use

I used Claude and Claude Code to plan the pivot from an earlier critical-thinking
app, document the API, and implement the services and tests in scoped work orders.
I used Codex to refine the interface, investigate issues I reported and update
the tests. My product decisions included practice across several negotiation
types, branching from a past round, and feedback based on the stored offers.

I ran the test suites and checked the app in my browser. I also asked several
models to review edge cases and set up a review agent for an additional pass.

## Known limitations

- There are no user accounts. Everyone who opens the same installation shares its
  negotiations.
- Live rounds, forks and new coach feedback need a running model. Saved data,
  scenario and argument editing, and closing an existing try remain available
  when the model is down.
- The argument rating can be wrong. That changes how soon an offer moves, never
  how far it can go.

## More documentation

| Document | Contents |
|---|---|
| [Runbook](docs/runbook.md) | Models, failures, timeouts, backup and troubleshooting |
| [Evaluation](docs/evaluation.md) | Eval commands, results and measurements |
| [Security](docs/security.md) | Risks, controls and dependency audit |
| [API and service contracts](CLAUDE.md) | Endpoints, validation rules and the AI service contract |
| [Gemini and fallback](docs/gemini.md) | Cloud model setup and the fallback chain |
| [Public demo](docs/vercel-local.md) | How the live demo is hosted |
| [Protected demo](docs/deployment-proposal.md) | A demo with a separate login for each guest |
| [Changelog](CHANGELOG.md) | Changes by round |
| Credits | [Statues and fonts](frontend/CREDITS.md), [other artwork](docs/credits.md) |
