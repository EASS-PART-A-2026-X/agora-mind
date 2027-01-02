# Agora Mind

**Confidence starts with a conversation.**

[![CI](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/workflows/ci.yml?query=branch%3Amain)

Agora Mind is a place to rehearse a negotiation before the real one: a raise, a
purchase or a freelance quote. You talk to an AI counterpart that gives ground
only when your argument earns it. Afterwards you see how far it would really
have gone.

[Live demo](https://agora-mind-capitan-ronik.vercel.app) ·
[Architecture](#architecture) ·
[AI models and backup](#ai-models-and-backup) ·
[Deployment](#deployment) ·
[PostHog analytics](#posthog-analytics) ·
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
into the default branch of a public project. Merge dates and commits were
checked against GitHub on 1 January 2027.

| Project | License | Recorded stars | Pull request | Contribution | Merged | Merge commit |
|---|---|---:|---|---|---|---|
| [JuliaLang/julia](https://github.com/JuliaLang/julia) | [License](https://github.com/JuliaLang/julia/blob/master/LICENSE.md) | At least 49,155 | [#64497](https://github.com/JuliaLang/julia/pull/64497) | Corrected the coefficient bounds in the `gcdx` documentation | 2026-10-30 | [f78c708](https://github.com/JuliaLang/julia/commit/f78c708381df6e92e73c88446477ebe7a33ef123) |
| [lima-vm/lima](https://github.com/lima-vm/lima) | [License](https://github.com/lima-vm/lima/blob/master/LICENSE) | 22,249 | [#5739](https://github.com/lima-vm/lima/pull/5739) | Corrected the macOS version required by the krunkit driver | 2026-11-06 | [b6a7f77](https://github.com/lima-vm/lima/commit/b6a7f7779db59efe705ff8f298c99b1dc886b1f2) |
| [a2ui-project/a2ui](https://github.com/a2ui-project/a2ui) | [License](https://github.com/a2ui-project/a2ui/blob/main/LICENSE) | At least 16,983 | [#4199](https://github.com/a2ui-project/a2ui/pull/4199) | Added a guide to parsing JSON-only model output, with TypeScript, Python and Dart examples | 2026-11-13 | [ff37bb7](https://github.com/a2ui-project/a2ui/commit/ff37bb75d3ef936d05c1619ee32a7c40200dd03f) |
| [unoplatform/uno](https://github.com/unoplatform/uno) | [License](https://github.com/unoplatform/uno/blob/master/License.md) | 10,107 | [#26203](https://github.com/unoplatform/uno/pull/26203) | Fixed a CI workflow that stopped before opening its sync pull request | 2026-12-19 | [72763e5](https://github.com/unoplatform/uno/commit/72763e554ff66677b21faca03a20cb4b6dc2837a) |

Star counts are historical snapshots, checked on 4 November 2026 for lima,
7 November for uno, and 26 November for julia and a2ui. Another merged pull
request, not counted toward the requirement, is
[repowise-dev/repowise #5019](https://github.com/repowise-dev/repowise/pull/5019).

## Architecture

The course app uses a microservices structure with three main services: a
frontend, a backend and an AI service. Each runs in its own container and
talks to the others over HTTP using JSON. The project also has a React frontend
and gateways for the web demo. These are extra parts around the same backend
and AI service.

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

### Why separate the services?

- **Frontend:** shows forms, the conversation and results. Streamlit is the
  original course interface; React is the interface used by the public demo.
  Both ask the backend to read or change data.
- **Backend:** owns the rules and the database. It checks inputs, calculates
  offers, controls when a try can close, and saves the result. Keeping this
  logic here gives both interfaces the same rules.
- **AI service:** handles model prompts, model selection and output checks.
  Its three main endpoints are `/assess` for argument ratings, `/reply` for
  the counterpart's words, and `/feedback` for coaching after a try closes.
  This keeps provider-specific code out of the backend and frontend.

For example, when a player sends a message:

1. The frontend sends it to the backend. React requests go through the web
   gateway first.
2. The backend checks that the try is active and still has rounds available.
3. After the opening round, it asks the AI service to rate the argument when
   an assessment is needed. The backend uses that rating to calculate an offer.
4. The AI service writes a reply using the offer supplied by the backend.
5. The backend checks the response and saves the round and offers together.
   The frontend then shows the saved result.

**The model writes words; code decides numbers.** The AI service rates each
argument as strong, fair or weak. The backend then decides whether the offer
moves and by how much. The hidden limit is never sent to the model, and every
model answer is validated before it is saved.

Round 1 opens at the starting values. Later arguments that move the counterpart
earn two offer-ladder steps when rated strong and one when rated fair; weak
arguments earn none. The backend bounds every offer by its hidden limit and
reveals that limit only in the outcome after the try closes. A round's message,
reply and offers are saved together.

This separation also makes testing easier: service tests can use fake HTTP
responses instead of a live model. Contract tests check that the backend and
AI service agree on the shape of their messages. The cost is more setup:
services need health checks, timeouts and clear errors when another service
cannot answer.

## Main libraries and tools

| Library or tool | Where it is used | Why I used it |
|---|---|---|
| FastAPI | Backend, AI service and React web gateway | Builds the HTTP APIs and checks requests; the backend and AI service also provide API documentation at `/docs` |
| Pydantic | API data models and AI output models | Defines the expected fields, types and allowed values, so bad data can be rejected before it is used |
| Pydantic AI | AI service | Connects the agents to model providers, returns structured output, and supports custom output checks and limits on model calls and tokens |
| SQLModel + SQLite | Backend | SQLModel maps Python models to database tables. SQLite keeps this small app's data in a file without a separate database server |
| HTTPX | Python calls between services | Sends HTTP requests with timeouts and lets tests replace real network responses |
| Tenacity | Backend AI client | Keeps retry rules explicit and limited when a call is worth trying again |
| Streamlit | Original frontend | Made it possible to build the course interface in Python and connect it to the API |
| React + TypeScript | Public web frontend | Builds the interactive interface; TypeScript helps catch mistakes in frontend data and component code |
| React Router + TanStack Query | React frontend | Handles page navigation, loading server data, caching reads and refreshing data after changes |
| Vite | React development and build | Runs the local frontend development server and creates the production files |
| PostHog Python SDK | Backend and frontend servers | Sends a small set of usage events to help understand how people practise |
| pytest, Vitest and Playwright | Tests | Check Python behavior, React behavior and complete browser flows |
| Pydantic Evals | AI evaluation suites | Runs synthetic cases against a real model and reports rule checks, quality signals and timing |
| Ruff + Prettier | Python and web code | Keep formatting consistent and catch common code issues |
| uv + npm | Dependencies | Install the Python and JavaScript dependencies from lockfiles |
| Docker Compose + Caddy | Local stack and demo | Compose starts the services together; Caddy forwards traffic through the configured gateways |

Pydantic and Pydantic AI have different jobs. Pydantic checks the structure of
data, such as whether a rating is `STRONG`, `FAIR` or `WEAK`. Pydantic AI runs
the model agents and connects those data models to the model responses.
Custom checks also look for problems such as invented numbers or missing
rounds in feedback. A valid structure does not guarantee good advice, so the
project also has model evaluations and known limitations below.

## AI models and backup

The quick start uses **local Gemma** through Docker Model Runner. It needs no
cloud API key. The cloud configuration uses **Gemini Flash-Lite** as the main
model, with optional **Groq** backup and local Gemma as the final fallback.
These models run inside the app's AI flow; the development assistants listed
in [AI use](#ai-use) helped me build the project.

| Role | Configuration | Purpose |
|---|---|---|
| Main cloud model | `AI_MODEL` (`google:gemini-3.5-flash-lite` in the Gemini overlay) | Handles normal cloud requests |
| Optional cloud backup | `AI_BACKUP_MODEL=groq:<model>` and `GROQ_API_KEY` | Tries a second cloud provider before using the local model |
| Local fallback | `AI_FALLBACK_MODEL` (local Gemma) | Gives the request another chance when the configured cloud route cannot answer |

With the full backup chain configured, the order is **Gemini → Groq → local
Gemma**. Temporary failures, such as quota errors, overload, connection
failures or timeouts, can move the request to the next provider. A provider
that fails is paused for a short time before it is tried again. All providers
share one request deadline, so adding backups does not mean waiting forever.
Gemma can be slower and may still run out of time.

Without the Groq backup configured, the Gemini-to-Gemma policy is narrower:
it handles quota errors and can also handle overload when
`AI_FALLBACK_ON_OVERLOAD=1`. A wrong main-provider key remains a visible
configuration error. Every model uses output checks; switching models does
not change the negotiation rules.

There is also a separate safety rule for invalid output. If the AI service
returns 502 for a reply, the backend uses a fixed, safe reply based on its own
offer. A 502 for an argument rating becomes `WEAK`, with no concession. Failed
coach feedback shows an error. A model connection failure does not become a
made-up conversation: if no usable provider answers, the round or fork is not
saved and the player can try again.

The Gemini overlay sets a configurable daily cloud-run cap, defaulting to
200. After that cap, requests use local Gemma. One negotiation round can use
more than one cloud run, and validation retries can make extra provider
requests. The cap is held in memory and resets on restart; it is a usage guard,
not a billing guarantee.

When a cloud model is selected, negotiation context is sent to that provider.
The backend keeps hidden limits out of the AI requests. Setup details and
the exact fallback rules are in [Gemini and fallback](docs/gemini.md).

## Deployment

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
from the private installation and protected demo.

The parts have different jobs:

- **Vercel** serves the React files and runs a small Node function that forwards
  `/api` requests. The browser uses one site address for the page and API.
- **Tailscale Funnel** provides the public HTTPS route to the Mac, so visitors
  can reach the demo without installing Tailscale.
- **Caddy and the web gateway** accept the allowed routes and apply request
  checks and limits before forwarding calls to the backend.
- **Docker Compose on the Mac** runs the backend, AI service and gateways.
  The SQLite file stays in a Docker volume when containers are replaced.
- **The route watcher** keeps the tunnel address registered with the Vercel
  function. The cached address is routing information; records stay in SQLite.

This setup lets me share the app while keeping the existing local model and
database on my computer. It also means the demo depends on that computer:
if it or its connection is unavailable, the Vercel page may still load while
practice is unavailable. Deployment is manual after verification; GitHub
Actions runs the checks described in [CI/CD](#cicd).

See the [deployment runbook](docs/vercel-local.md) for routing and recovery.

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

The first start of a fresh database adds ten example negotiations and their
talking points. Startup markers prevent deleted examples from returning on
later starts. To stop:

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
the React tests need Node 22.12+. Unit tests use fake services and model
responses, so they need no model or provider key. Run from the repository root.
Keep analytics and model configuration disabled for these checks:

```sh
export AI_MODEL="" AI_SERVICE_URL="" POSTHOG_API_KEY="" AI_DAILY_REQUEST_LIMIT=""
```

| Suite | Command |
|---|---|
| Backend | `(cd backend && uv sync --locked && uv run pytest)` |
| AI service | `(cd ai-service && uv sync --locked && uv run pytest)` |
| Streamlit frontend | `(cd frontend && uv sync --locked && uv run pytest)` |
| React frontend and API bridge | `npm --prefix frontend-web ci && npm --prefix frontend-web test` |
| React gateway, including analytics | `uv run --project backend --locked python -m unittest discover -s deploy/web -v` |
| Dashboard and utility scripts | `python3 -m unittest discover -s scripts` |
| Deployment configuration | `python3 deploy/check_config.py` |

The gateway uses the backend dependency set, matching its Docker image and
including the PostHog SDK. To repeat the React format and production-build
checks used in CI:

```sh
npm --prefix frontend-web run check
npm --prefix frontend-web run build
```

### Local verification, 1 January 2027

These checks were rerun against the working tree during this README review:

| Suite | Result |
|---|---:|
| Backend | 891 passed |
| AI service | 443 passed |
| Streamlit frontend | 394 passed |
| React frontend and API bridge | 61 passed |
| React gateway, including analytics | 20 passed |
| Dashboard and utility scripts | 2 passed |

React formatting and production build, deployment configuration checks and
the local/e2e Compose configuration checks also passed. Test discovery found
21 regular React browser checks and 4 analytics browser checks. The browser
checks and live model evaluations were not rerun during this review; their
earlier results are dated separately. These local results include changes
that are not covered by the linked GitHub CI run.

### Browser checks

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

For React browser checks, first finish and remove any previous `agora-e2e`
stack. Install dependencies and the browser:

```sh
npm --prefix frontend-web ci
npm --prefix frontend-web exec -- playwright install chromium
```

Then run the regular browser files against local Gemma. The subshell removes
its test stack even if a browser check fails:

```sh
(
  set -eu
  if [ -n "$(docker ps -aq --filter label=com.docker.compose.project=agora-e2e)" ]; then
    echo 'Finish the existing agora-e2e run first.' >&2
    exit 1
  fi
  trap 'docker compose -p agora-e2e down -v --remove-orphans' EXIT
  docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml up --build -d --wait
  docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.web.yaml -f deploy/web/compose.e2e.yaml up --build -d --wait
  npm --prefix frontend-web run test:e2e -- \
    e2e/flows.spec.ts e2e/continuity.spec.ts e2e/deal-controls.spec.ts \
    e2e/design-parity.spec.ts e2e/how.spec.ts e2e/how-audio.spec.ts \
    e2e/pending-reply.spec.ts e2e/recovery.spec.ts
)
```

The analytics browser file needs a separate memory-only event sink. After
installing dependencies and Chromium above, run its helper instead. It checks
analytics, then repeats selected navigation and practice checks with tracking
disabled, and removes its stack on exit. It sends nothing to a live PostHog
project:

```sh
frontend-web/scripts/verify-analytics.sh
```

**Current test wiring:** `frontend-web/scripts/verify.sh` and the Extended
checks React job still select every browser file without the analytics sink.
With the new `analytics.spec.ts`, they need that sink or a separate file
selection. Use the two browser paths above for the current working tree.
The normal CI unit/build checks are separate from this browser setup.

### CI/CD

CI means that GitHub Actions checks a change when a pull request is opened or
updated, and after a push to `main`. This helps catch broken code before it
is published. The release step is manual in this project: a passing workflow
does not automatically update the live demo.

| Workflow | Runs | Checks |
|---|---|---|
| [CI](.github/workflows/ci.yml) | Every pull request and push to `main` | Locked Python dependency installation, Ruff lint/format and pytest for backend, AI service and Streamlit; React format checks, unit tests and production build; clean-checkout Compose startup and health checks; advisory dependency audit |
| [Extended checks](.github/workflows/extended.yml) | Manually via Actions → Extended checks → Run workflow | Streamlit browser flow and service recovery; React browser and gateway checks (see the analytics wiring note above); protected-demo security and bounded local load checks |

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

Recorded results for `google:gemini-3.5-flash-lite` on synthetic cases, one run
each, 28 December 2026:

| Suite | Cases | Errors | Rule checks | Agreement with draft labels | Median time |
|---|---:|---:|---|---|---:|
| Replies | 13 | 0 | All passed | | 1.04 s |
| Argument ratings | 37 | 0 | All passed | Strength 0.68, basis 0.73 | 0.72 s |
| Coach feedback | 10 | 0 | All passed | Tactic 0.89 | 1.58 s |

The rule checks cover invented numbers, forbidden words, prompt injection and
repeated arguments. The labels are still marked as unreviewed in the case
files, so agreement is not the same as accuracy. These are recorded results
from 28 December, not a new evaluation of every later code change. Commands,
limits and earlier results are in
[docs/evaluation.md](docs/evaluation.md).

## PostHog analytics

I use PostHog to understand how people use the practice flow: do they start a
try, send a message, finish it, ask for feedback or try a different answer?
This helps me decide which parts of the product need attention.

| Event | What it helps me understand |
|---|---|
| `screen_viewed` | Which screens people reach, including setup, practice and outcome |
| `scenario_created`, `scenario_copied` | Whether people prepare their own negotiation or copy one to another difficulty |
| `attempt_started`, `round_sent` | Whether people start practising and continue the conversation |
| `attempt_closed` | Whether a try ends with a deal or no deal, and how many rounds it used |
| `attempt_forked` | Whether people use the option to try a different answer from an earlier round |
| `feedback_requested` | Whether people ask for coaching and whether that request succeeds |

The dashboard follows sequences such as **start → message → close → request
feedback**. It also shows the average rounds per finished try and failed
feedback requests. These counts show usage; they do not prove that someone's
negotiation skills improved.

Tracking is **off by default** and is enabled with `POSTHOG_API_KEY` on the
servers. `POSTHOG_HOST` selects the ingestion host; an empty value uses the EU
host. The demo reads these from `DEMO_POSTHOG_API_KEY` and `DEMO_POSTHOG_HOST`
in its private environment file. React sends fixed screen names through the web
gateway; the backend sends action events after their result is known. Both
use the same random session ID. The PostHog token stays on the server.

Events include counts and categories such as difficulty, argument rating and
deal status. They do not include messages, arguments, titles, names, profile
data or offer values. React keeps the session ID only in memory: a reload or
a new tab starts another session. There are no analytics cookies, browser
PostHog SDK or session recordings, and location lookup is disabled. A session
count is therefore not a count of unique people.

Analytics failures do not block practice. Automated checks use fake capture
or a memory-only event sink, so test negotiations do not reach the live
PostHog project. Setup, dashboard definitions and privacy details are in
[Analytics](docs/analytics.md).

## Security

- Model keys stay in ignored environment files or server secrets and reach only
  the AI service. The Vercel route-registration key stays in server processes;
  it is never included in the React bundle.
- User text is treated as data. A successful prompt injection could make the
  counterpart concede sooner, but never beyond its hidden limit.
- Containers run as a non-root user with no extra privileges, and local ports are
  open to this computer only.
- [PostHog analytics](#posthog-analytics) are off by default and collect only
  the usage events described above, without the text people type.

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
| EX3 | Continuous integration | [CI/CD](#cicd). Latest green `main` run checked on 1 January 2027: [CI run](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/runs/53149905969), commit `76e62bf`. [All runs](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/workflows/ci.yml?query=branch%3Amain) |
| EX3 | Three merged upstream pull requests | [Four merged](#open-source-contributions) |
| EX3 | Narrated product demo in English | Pending |
| EX3 | Individual understanding note | [My understanding of the project](#my-understanding-of-the-project) |

The linked CI run verifies its recorded commit, not later local edits or the
manual Extended checks workflow. The commands above describe the current
working tree; test totals change as the suites grow.
The submitted versions of the first two assignments are tagged
`ex1_submitted` and `ex2-submitted`.

## AI use

I used AI tools during development for planning, implementation, design and
updates about work on GitHub.

| Tool | How I used it |
|---|---|
| Claude and Claude Code | Mainly for the architecture: planning the move from the earlier critical-thinking app, dividing responsibilities between services, documenting the API, and implementing services and tests in small work orders |
| ChatGPT, including Codex | Used heavily for interface design and application logic, investigating problems, refining the user flow, and work on PostHog analytics and deployment |
| Muze | Updates from GitHub about some pull requests and their CI/CD status, to help me follow the work and check results |

My product decisions included practice across several negotiation types,
trying a different answer from a past round, and coaching based on the saved
conversation and offers. I ran test suites and checked the app in my browser.
I also used model reviews to look for edge cases. Those reviews support the
checks; they do not replace tests or my understanding of the code.

## My understanding of the project

My main focus in Agora Mind was the user experience, application logic,
PostHog analytics and deployment. I used AI tools to help develop these parts,
and I understand how they connect to the rest of the system.

The project separates the interface, backend and AI service. The interface
shows the conversation and sends requests. The backend checks those requests,
applies the negotiation rules and saves the data. The AI service rates
arguments, writes the counterpart's replies and gives coaching feedback.

An important design choice is that the backend controls the numbers. The AI
rates an argument, but the backend decides whether the offer changes and by
how much. The model cannot choose a new price or go beyond the counterpart's
hidden limit. Pydantic checks the structure of requests and responses, while
Pydantic AI connects the agents to the models and supports output validation.

I understand why the project needs backup models. A cloud provider can become
unavailable, reach a quota or respond too slowly. When configured, the system
can try Gemini, then Groq, then local Gemma. The local model gives another
option, but it can be slower and can also fail.

PostHog helps me understand the practice flow: whether people start, finish,
request feedback or try another answer. It records selected events and
categories without collecting the negotiation text. These measurements show
how people use the app; they do not prove that their negotiation skills
improved.

For deployment, Vercel hosts the React interface and an API forwarding
function. The backend, database and AI service run on my Mac, reached through
Tailscale Funnel. This means the public demo depends on my computer and
internet connection.

I also understand the difference between testing and deployment. CI checks
code, tests and builds, while publishing the demo is a separate manual step.
Tests with fake model responses check application behavior; real-model
evaluations are needed to assess the AI's output quality.

## Known limitations

- The public demo and standard local app have no user accounts. Everyone who
  opens the same installation shares its negotiations. The optional protected
  demo has a separate access setup.
- Live rounds, forks and new coach feedback need a running model. Saved data,
  scenario and argument editing, and closing an existing try remain available
  when the model is down.
- The argument rating can be wrong. It affects whether an offer moves and how
  many steps that round earns. The backend still prevents every offer from
  going beyond the hidden limit.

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
