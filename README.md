# socratic-mind

**Socratic Argument Engine & Critical Thinking Gym.** socratic-mind trains critical thinking by acting as an intellectual adversary instead of an agreeable chatbot: the user states a thesis about a dilemma, and the system challenges it, names logical fallacies from a fixed list, and guides the user through exactly three Socratic turns that end in a structured synthesis report. The full project has three services: a Streamlit frontend, a FastAPI backend that owns the database and the session state machine, and an internal AI service.

> **EX2 scope: this repository contains the backend and the frontend.** There is no AI service yet. The backend (EX1) is a CRUD API for dilemmas and Socratic sessions, with Pydantic validation, persistent SQLite storage, automated tests and a Dockerfile. The frontend (EX2) is a Streamlit page that lists, adds, edits and deletes dilemmas, and starts, advances and deletes sessions, reaching data only through the backend's HTTP API.
>
> In EX2, **Next turn** only moves a session one step through the state machine; the Socratic questions arrive with the AI service in EX3.

Streamlit fits this product because its UI is a handful of forms and lists that can be built in plain Python without writing any JavaScript. The cost is that every click reruns the whole script, so the page reloads both lists on each interaction, and text typed into a form exists only in the browser until it is submitted.

## Contents

- [Prerequisites](#prerequisites)
- [Get the code](#get-the-code)
- [Run locally](#run-locally)
- [Run with Docker](#run-with-docker)
- [Configuration: DATABASE_URL](#configuration-database_url)
- [Run the frontend](#run-the-frontend)
- [Test the frontend](#test-the-frontend)
- [Manual checks](#manual-checks)
- [API](#api)
- [Rules you might not expect](#rules-you-might-not-expect)
- [Project layout](#project-layout)
- [Open-source contributions](#open-source-contributions)
- [AI-use note](#ai-use-note)

## Prerequisites

| Tool | Used for | Install |
|---|---|---|
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python, dependencies, running the app and tests locally | `brew install uv` or `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [Docker](https://docs.docker.com/get-docker/) | Building and running the container (Docker Desktop must be **running**) | Docker Desktop or Docker Engine |
| git, curl | Cloning and calling the API | Usually preinstalled on macOS and Linux |

You do not need to install Python yourself. The backend needs Python 3.12 or newer and the frontend Python 3.14, and `uv sync` downloads a suitable version if none is installed.

## Get the code

```bash
git clone https://github.com/EASS-PART-A-2026-X/socratic-mind.git
cd socratic-mind/backend
```

**The backend sections (Run locally, Run with Docker, Configuration) are run from the `backend/` folder. The frontend sections are run from `frontend/`.**

## Run locally

```bash
# 1. Install the exact locked dependencies (including dev tools) into backend/.venv
uv sync

# 2. Start the API on http://127.0.0.1:8000 (Ctrl+C to stop)
uv run uvicorn app.main:app --reload
```

On startup the app creates the database file `backend/data/app.db` and seeds 4 example dilemmas, validated like any POST body. Restarting doesn't duplicate them.

In a second terminal:

```bash
curl -sS localhost:8000/health
# {"status":"ok"}
```

Interactive API docs are at http://127.0.0.1:8000/docs.

### Tests and code quality

```bash
uv run pytest                 # 62 tests
uv run ruff check .           # lint
uv run ruff format --check .  # formatting
```

The tests don't need the server running. Each test uses its own in-memory SQLite database, so they never touch `data/app.db` or the Docker volume. The tests in `test_persistence.py` are the exception: they need a real file, so they use a temporary SQLite file that pytest deletes afterwards.

## Run with Docker

> Local and Docker both use port 8000. **Stop the local server (Ctrl+C) before starting the container.**

```bash
# Build the image (dependencies from uv.lock, without dev tools)
docker build -t socratic-mind-backend .

# Remove any old container with this name (no output if there is none)
docker rm -f backend

# Run it: port 8000 on localhost only, database on the named volume "backend-data"
docker run -d --name backend -p 127.0.0.1:8000:8000 -v backend-data:/app/data socratic-mind-backend

# Check health (retries while the server starts)
curl -sS --retry 10 --retry-all-errors --retry-delay 1 localhost:8000/health
# {"status":"ok"}

# The app runs as a non-root user
docker exec backend id
# uid=10001(appuser) gid=10001(appuser) groups=10001(appuser)
```

You may see `curl: (52) Empty reply from server` once before `{"status":"ok"}`. That is the first retry arriving before the server is ready, and it's harmless.

### Check that data survives removing the container

The SQLite file lives in the named volume `backend-data`, not in the container. Removing the container doesn't remove the volume.

```bash
# 1. Create a dilemma
curl -sS -X POST localhost:8000/dilemmas -H 'Content-Type: application/json' \
  -d '{"title":"Persistence check","prompt":"Will this survive docker rm?","category":"test"}'

# 2. Remove the container completely, then start a new one with the same volume
docker rm -f backend
docker run -d --name backend -p 127.0.0.1:8000:8000 -v backend-data:/app/data socratic-mind-backend

# 3. The dilemma is still listed
curl -sS --retry 10 --retry-all-errors --retry-delay 1 localhost:8000/dilemmas
```

### Clean up

```bash
docker rm -f backend             # stop and remove the container (data is kept)
docker volume rm backend-data    # delete the data permanently
```

## Configuration: DATABASE_URL

`DATABASE_URL` is the backend's only setting. It's a SQLAlchemy database URL that tells the backend where to store its data. The app creates the folder for a SQLite file if it doesn't exist.

| Where | Value | Database file |
|---|---|---|
| Local (default in the code) | `sqlite:///data/app.db` | `backend/data/app.db`. The path is relative to the folder you start the app from, so start it from `backend/`. |
| Docker (set in the Dockerfile) | `sqlite:////app/data/app.db` | `/app/data/app.db`, inside the `backend-data` volume. Four slashes means an absolute path. |

The app reads the **environment variable** only. It doesn't load a `.env` file by itself. [`.env.example`](.env.example) at the repo root shows the variable and its default. To use it:

```bash
cp ../.env.example ../.env                                      # then edit ../.env if you want
uv run --env-file ../.env uvicorn app.main:app --reload         # local
DATABASE_URL=sqlite:///data/other.db uv run uvicorn app.main:app  # or a one-off override
```

In Docker, keep the database under `/app/data`. That folder is the volume, and it's the only place the non-root user is allowed to write.

## Run the frontend

The frontend needs the backend running. Use two terminals and leave both open.

**Terminal 1, the backend** (from `backend/`):

```bash
uv sync
uv run uvicorn app.main:app --reload
```

**Terminal 2, the frontend** (from `frontend/`):

```bash
uv sync
uv run streamlit run streamlit_app.py
```

Open http://localhost:8501.

The frontend finds the backend through the environment variable `BACKEND_URL`, default `http://localhost:8000`. Like the backend, it reads the environment variable only, not a `.env` file. To point it somewhere else:

```bash
BACKEND_URL=http://localhost:9000 uv run streamlit run streamlit_app.py
```

The page uses a dark "agora at dusk" theme, and each session shows its three turns as ✓ done, ◉ now and ○ to come, with an olive badge once it is completed. The theme loads its fonts (GFS Didot and Alegreya) from Google Fonts, so without internet access the page falls back to a standard serif font.

The page shows a **Refresh** button near the top. It only reloads the data, in the same browser session. If the backend is down or answers with an error, the page shows a sentence saying what happened and what to do next, never a traceback.

## Test the frontend

From `frontend/`:

```bash
uv run pytest                 # 14 tests
uv run ruff check .           # lint
uv run ruff format --check .  # formatting
```

These tests don't need the backend or the frontend running. They run the page in-process with Streamlit's AppTest and fake the backend's HTTP answers with respx. `tests/test_boundary.py` checks that the page imports nothing but `api`, `streamlit` and `string`.

The browser test in `e2e/` drives the real app in Chromium. Install the browser once:

```bash
uv run playwright install chromium
```

Then **start the backend and the frontend first** (the two terminals in [Run the frontend](#run-the-frontend)), and in a third terminal, from `frontend/`:

```bash
uv run pytest e2e --base-url http://localhost:8501   # 1 test
```

It adds a dilemma with a unique title, starts a session on it, reloads the page, checks the session is listed at "Turn 1 of 3", then deletes the session and the dilemma through the UI. It cleans up after itself, but it does write to your real database while it runs. A plain `uv run pytest` doesn't collect `e2e/`.

## Manual checks

Start the backend and the frontend as in [Run the frontend](#run-the-frontend), and open http://localhost:8501.

**Backend stopped, then restored**

1. In terminal 1, stop the backend with Ctrl+C.
2. In the browser, press **Refresh**.
   The page shows, at the top: `Cannot reach the backend at http://localhost:8000. Start it (uv run uvicorn app.main:app --reload in backend/) and press Refresh.` The tabs are gone.
3. Start the backend again: `uv run uvicorn app.main:app --reload`.
4. Press **Refresh**. The error is gone and the four tabs are back.

**The thesis draft survives a stopped backend**

1. Open the **Start a session** tab, choose a dilemma and type a thesis.
2. Stop the backend with Ctrl+C.
3. Press **Start session**. The page shows the `Cannot reach the backend at http://localhost:8000. …` sentence at the top, and no session is created.
4. Start the backend again and press **Refresh**.
5. Open the **Start a session** tab. Your thesis is still in the box.

The draft is kept only once **Start session** has been pressed. A Streamlit form sends its text to the server only on submit, so a thesis typed and never submitted is lost if you press Refresh while the backend is down.

**Invalid input is explained in words**

1. Open the **Add a dilemma** tab. Type a title and a category, and leave **Prompt** empty.
2. Press **Add dilemma**. The page shows `Please fix: prompt: String should have at least 1 character`, which names the field, and no dilemma is added.

## API

Base URL: `http://127.0.0.1:8000`. Requests and responses are JSON.

| Method | Path | What it does | Success |
|---|---|---|---|
| GET | `/health` | Liveness check, returns `{"status":"ok"}` | 200 |
| POST | `/dilemmas` | Create a dilemma | 201 |
| GET | `/dilemmas` | List all dilemmas, by id | 200 |
| GET | `/dilemmas/{id}` | Get one dilemma | 200 |
| PATCH | `/dilemmas/{id}` | Change some fields of a dilemma | 200 |
| DELETE | `/dilemmas/{id}` | Delete a dilemma that has no sessions | 204 |
| POST | `/sessions` | Start a session for a dilemma (state `TURN_1`) | 201 |
| GET | `/sessions` | List all sessions, by id | 200 |
| GET | `/sessions/{id}` | Get one session | 200 |
| PATCH | `/sessions/{id}` | Edit the thesis and/or advance the state one step | 200 |
| DELETE | `/sessions/{id}` | Delete a session | 204 |

### Fields

| Resource | Field | Rules |
|---|---|---|
| Dilemma | `id` | Set by the server |
| | `title` | Required, 1–120 characters |
| | `prompt` | Required, not empty |
| | `category` | Required, 1–50 characters (free text, e.g. `ethics`) |
| Session | `id` | Set by the server |
| | `dilemma_id` | Required on create, must be an existing dilemma, can't be changed |
| | `thesis` | Required, not empty |
| | `state` | `TURN_1` → `TURN_2` → `TURN_3` → `COMPLETED`. Always starts at `TURN_1`. |
| | `created_at` | Set by the server (UTC), can't be changed |

Leading and trailing spaces are removed from text fields, so `"   "` counts as empty.

### Examples

These run in order on a **fresh** database, which has the 4 seed dilemmas with ids 1–4, so the new dilemma gets id 5 and the new session id 1. On an existing database, use the ids returned by the create calls. `-w` prints the HTTP status code after each response.

**Dilemmas**

```bash
# Create → 201
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/dilemmas \
  -H 'Content-Type: application/json' \
  -d '{"title":"Is honesty always good?","prompt":"Should you tell a painful truth when a kind lie would spare someone?","category":"ethics"}'

# List → 200
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/dilemmas

# Read one → 200
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/dilemmas/5

# Update only the title → 200
curl -sS -w '\nHTTP %{http_code}\n' -X PATCH localhost:8000/dilemmas/5 \
  -H 'Content-Type: application/json' -d '{"title":"Is honesty always the best policy?"}'
```

**Sessions**

```bash
# Create (starts at TURN_1) → 201
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/sessions \
  -H 'Content-Type: application/json' \
  -d '{"dilemma_id":5,"thesis":"Honesty is always right because trust depends on it."}'

# List → 200, read one → 200
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/sessions
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/sessions/1

# Advance one step, TURN_1 → TURN_2 → 200
curl -sS -w '\nHTTP %{http_code}\n' -X PATCH localhost:8000/sessions/1 \
  -H 'Content-Type: application/json' -d '{"state":"TURN_2"}'
```

**Delete** (the session first, because a dilemma with sessions can't be deleted)

```bash
curl -sS -w 'HTTP %{http_code}\n' -X DELETE localhost:8000/sessions/1   # → 204
curl -sS -w 'HTTP %{http_code}\n' -X DELETE localhost:8000/dilemmas/5   # → 204
```

## Rules you might not expect

| Situation | Status | Example |
|---|---|---|
| The id doesn't exist (GET, PATCH or DELETE) | **404** | `GET /dilemmas/999` |
| Invalid input: missing or empty field, title over 120 characters, wrong type, unknown state such as `TURN_4` | **422** | `POST /dilemmas` with `"title": ""` |
| A field the client may not set: `id`, `state` on create, `dilemma_id` or `created_at` on update | **422** | `POST /sessions` with `"state": "COMPLETED"` |
| `null` in a PATCH body (leave a field out to keep it unchanged) | **422** | `PATCH /dilemmas/1` with `{"title": null}` |
| A session pointing to a dilemma that doesn't exist | **422** | `POST /sessions` with `"dilemma_id": 999` |
| Deleting a dilemma that still has sessions | **409** | Delete its sessions first |
| A session state that skips a step | **409** | `TURN_1` → `TURN_3` |
| A session state that goes backwards or stays the same | **409** | `TURN_2` → `TURN_1` |
| Any change to a `COMPLETED` session, including editing the thesis | **409** | `PATCH` with `{"thesis": "..."}` |
| Deleted seed dilemma | — | Seeding matches on title, so a deleted seed dilemma is added back on the next restart |

To try the errors (after the create examples above, before deleting):

```bash
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/dilemmas/999                     # 404
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/sessions \
  -H 'Content-Type: application/json' -d '{"dilemma_id":999,"thesis":"x"}'           # 422
curl -sS -w '\nHTTP %{http_code}\n' -X PATCH localhost:8000/sessions/1 \
  -H 'Content-Type: application/json' -d '{"state":"COMPLETED"}'                     # 409 (skips TURN_3)
curl -sS -w '\nHTTP %{http_code}\n' -X DELETE localhost:8000/dilemmas/5             # 409 (has a session)
```

## Project layout

```
.
├── README.md
├── .env.example
├── CLAUDE.md                   # rules, backend contract and UI contract for EX2
├── proposal.md                 # full project proposal
├── frontend/
│   ├── pyproject.toml          # dependencies, pytest and ruff settings
│   ├── uv.lock                 # exact locked versions
│   ├── .python-version         # 3.14
│   ├── .streamlit/config.toml  # headless, localhost only, no usage stats, night theme colors and fonts
│   ├── streamlit_app.py        # the page: tabs, forms, messages
│   ├── api.py                  # the only file that talks HTTP: BACKEND_URL, timeout, errors
│   ├── tests/
│   │   ├── test_app.py         # AppTest + respx: lists, forms, request bodies, error states
│   │   └── test_boundary.py    # the page imports only api, streamlit and string
│   └── e2e/
│       └── test_e2e.py         # Playwright flow against the running app
└── backend/
    ├── Dockerfile
    ├── .dockerignore
    ├── pyproject.toml          # dependencies, pytest and ruff settings
    ├── uv.lock                 # exact locked versions
    ├── app/
    │   ├── main.py             # app factory, startup (tables + seed), /health
    │   ├── db.py               # DATABASE_URL, engine, DB session dependency
    │   ├── models.py           # tables and request validation
    │   ├── seed.py             # the 4 seed dilemmas
    │   └── routers/
    │       ├── dilemmas.py
    │       └── sessions.py     # includes the one-step state rule
    └── tests/
        ├── conftest.py         # in-memory app fixture
        ├── test_dilemmas.py
        ├── test_sessions.py
        └── test_persistence.py # restart, DATABASE_URL, seed and foreign-key tests
```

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

## AI-use note
**Tools:** Claude Code (wrote the code, tests, Dockerfile and README from my work orders),
Claude chat and Gemini (reviewed my project idea and proposal against the course requirements;
in EX2, Claude chat also proposed the visual design and reviewed the frontend against
CLAUDE.md and the course pages).
I went back and forth between Claude and Gemini, comparing their feedback on each version
of the proposal, to arrive at the design that fit the requirements best.

**What I asked for:** a review of whether my project idea fits the EASS three-service
requirements; help refining the proposal (fixed fallacy enum, 3-turn state machine,
separating CI tests from model evaluation); three work orders for Claude Code covering
the CRUD API with tests, the backend Dockerfile, and the README with .env.example;
and help with git, GitHub and pull requests.

**What I changed or rejected:** I rejected a design with a fourth background-worker
service and free-text fallacy labels, and kept a fixed enum and three services. After
reviewing the generated code, I asked to enforce one-step state transitions, lock
dependencies with uv.lock, add ruff, switch the test client to httpx2, and use
Python 3.14 in the image to match my local environment.

**How I verified it (EX1):** ran `uv run pytest` (62 passed), `uv run ruff check .` and
`uv run ruff format --check .`, built and ran the Docker image, checked that it runs
as uid 10001, and confirmed a dilemma survived removing and restarting the container.

### EX2: the frontend

**What I asked for:** a check of the backend contract in CLAUDE.md against the code,
then one work order per step for Claude Code: the `frontend/` uv project and `api.py`;
the dilemma tabs; edit and delete; the session tabs; AppTest, respx and boundary tests
written against the UI contract before the error states existed; the error boundary in
`api.py` and the four page states; keeping the start-session thesis across a stopped
backend; a Playwright end-to-end test; this README section; and a night theme ("the agora at
dusk": an inline-SVG sky, a Greek key border, an owl emblem and olive dividers, with colors
and fonts in config.toml).

**What I changed or rejected:** I added the contract gaps the check found (extra keys in
422 errors, 422 for a non-integer id in the path, body checked before 404/409, `Z` on
`created_at`) to CLAUDE.md. The Lecture 4 page imports `httpx` to catch errors, which my
rules forbid, so I chose to re-export the error class from `api.py` instead. When AppTest
could not reproduce the lost thesis draft, I asked for a stop instead of a workaround,
and the loss was then confirmed and the fix checked in a real browser.
A theme module proposed in Claude chat broke my CLAUDE.md rules (allowed imports, one
static CSS string, data-testid selectors, the h1 text), and Claude Code stopped instead of
applying it. I updated the Design section first and kept the CSS in `streamlit_app.py`.
After a contrast check I set `greenTextColor`, so olive text stays above 4.5:1.

**How I verified it (EX2):** on commit `087f5ee` (macOS, Python 3.14, Streamlit 1.67), from
`frontend/`: `uv run pytest` (14 passed), `uv run ruff check .` and
`uv run ruff format --check .` (clean), and with both services running,
`uv run pytest e2e --base-url http://localhost:8501` (1 passed). To check that a test
catches a real fault, I removed the `try` around the list calls: `test_backend_down`,
`test_list_answers_500` and `test_start_thesis_survives_a_stopped_backend` failed on
`assert not at.exception` (3 failed, 11 passed), and all 14 passed again after
`git restore streamlit_app.py`. I followed the three manual checks
above in the browser. Limits: the AppTest tests use backend replies I wrote by hand, so
only the e2e test checks the real backend contract, and it covers add, start, reload and
delete, not edit or the error states.