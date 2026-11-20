# socratic-mind

**Negotiation training with a counterpart that has real limits.** You describe a negotiation you are about to have (a salary and job terms, a purchase, a freelance price), list what you are negotiating over with your starting point and your target, and practise it as a conversation of up to 10 rounds. At any round you can fork the conversation and try a different answer, without losing the original. When you close, you see what the other side would really have accepted and how much you left on the table. These numbers are computed by the backend code, not judged by a model.

Originally a Socratic critical-thinking app; pivoted in Nov 2026 to negotiation training.
<!-- TODO: add "with the instructor's approval" to the line above only after the approval is confirmed. -->

> **EX1 scope: this branch contains the backend only.** The frontend, the AI service, Docker Compose, deployment and PostHog analytics come in later exercises. In EX1 nobody answers your messages yet: each round stores your message, and the counterpart's reply (`counterpart_message`) stays `null` until the AI service exists (EX3).
>
> The `frontend/` folder still holds the EX2 Streamlit page of the Socratic app. It calls endpoints that no longer exist and will be rebuilt for negotiation later. The last state of the Socratic app is tagged `socratic-final`.

## Contents

- [Prerequisites](#prerequisites)
- [Get the code](#get-the-code)
- [Run locally](#run-locally)
- [Run with Docker](#run-with-docker)
- [Configuration: DATABASE_URL](#configuration-database_url)
- [API](#api)
- [Rules you might not expect](#rules-you-might-not-expect)
- [Design decisions](#design-decisions)
- [Project layout](#project-layout)
- [Open-source contributions](#open-source-contributions)
- [AI-use note](#ai-use-note)

## Prerequisites

| Tool | Used for | Install |
|---|---|---|
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python, dependencies, running the app and tests locally | `brew install uv` or `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [Docker](https://docs.docker.com/get-docker/) | Building and running the container (Docker Desktop must be **running**) | Docker Desktop or Docker Engine |
| git, curl | Cloning and calling the API | Usually preinstalled on macOS and Linux |

You do not need to install Python yourself. The backend needs Python 3.12 or newer, and `uv sync` downloads a suitable version if none is installed. The Docker image uses Python 3.14.

## Get the code

```bash
git clone -b pivot/negotiation https://github.com/EASS-PART-A-2026-X/socratic-mind.git
cd socratic-mind/backend
```

**Every command below runs from the `backend/` folder.**

## Run locally

```bash
# 1. Install the exact locked dependencies (including dev tools) into backend/.venv
uv sync

# 2. Start the API on http://127.0.0.1:8000 (Ctrl+C to stop)
uv run uvicorn app.main:app --reload
```

On startup the app creates the database file `backend/data/app.db` and adds 3 example scenarios, one of each kind. Restarting doesn't duplicate them.

In a second terminal:

```bash
curl -sS localhost:8000/health
# {"status":"ok"}
```

Interactive API docs are at http://127.0.0.1:8000/docs.

### Tests and code quality

```bash
uv run pytest                 # 344 tests
uv run ruff check .           # lint
uv run ruff format --check .  # formatting
```

The tests don't need the server running. Most use their own in-memory SQLite database, so they never touch `data/app.db` or the Docker volume. The tests that need a real file (restart, `DATABASE_URL`, seed, foreign keys) use temporary SQLite files that pytest deletes afterwards. Any warning fails the run (`filterwarnings = ["error"]`).

## Run with Docker

> Local and Docker both use port 8000. **Stop the local server (Ctrl+C) before starting the container.**

```bash
# Build the image (dependencies from uv.lock, without dev tools)
docker build -t negotiation-backend .

# Remove any old container with this name (an error message if there is none is fine)
docker rm -f backend

# Run it: port 8000 on localhost only, database on the named volume "backend-data"
docker run -d --name backend -p 127.0.0.1:8000:8000 -v backend-data:/app/data negotiation-backend

# Check health (retries while the server starts)
curl -sS --retry 10 --retry-all-errors --retry-delay 1 localhost:8000/health
# {"status":"ok"}

# The app runs as a non-root user
docker exec backend id
# uid=10001(appuser) gid=10001(appuser) groups=10001(appuser)
```

You may see `curl: (52) Empty reply from server` once before `{"status":"ok"}`. That is the first retry arriving before the server is ready, and it's harmless. Docker's own health status (`docker inspect --format '{{.State.Health.Status}}' backend`) shows `starting` for about 30 seconds, until the first health check runs.

### Check that data survives removing the container

The SQLite file lives in the named volume `backend-data`, not in the container. Removing the container doesn't remove the volume.

```bash
# 1. Create a scenario
curl -sS -X POST localhost:8000/scenarios -H 'Content-Type: application/json' \
  -d '{"title":"Persistence check","kind":"FREELANCE","counterpart":"the client","items":[{"name":"Day rate","unit":"CURRENCY","direction":"MORE","start_value":1200,"target_value":1500}]}'

# 2. Remove the container completely, then start a new one with the same volume
docker rm -f backend
docker run -d --name backend -p 127.0.0.1:8000:8000 -v backend-data:/app/data negotiation-backend

# 3. "Persistence check" is still listed
curl -sS --retry 10 --retry-all-errors --retry-delay 1 localhost:8000/scenarios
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
cp ../.env.example ../.env                                        # then edit ../.env if you want
uv run --env-file ../.env uvicorn app.main:app --reload           # local
DATABASE_URL=sqlite:///data/other.db uv run uvicorn app.main:app  # or a one-off override
```

In Docker, keep the database under `/app/data`. That folder is the volume, and it's the only place the non-root user is allowed to write.

## API

Base URL: `http://127.0.0.1:8000`. Requests and responses are JSON.

| Method | Path | What it does | Success |
|---|---|---|---|
| GET | `/health` | Liveness check, returns `{"status":"ok"}` | 200 |
| POST | `/scenarios` | Create a scenario with 1–6 items; the server draws a hidden limit for each item | 201 |
| GET | `/scenarios?offset=&limit=` | List scenarios by id (`offset` ≥ 0, default 0; `limit` 1–100, default 50) | 200 |
| GET | `/scenarios/{id}` | Get one scenario with its items | 200 |
| PATCH | `/scenarios/{id}` | Change some fields; `items` replaces the whole list | 200 |
| DELETE | `/scenarios/{id}` | Delete a scenario and its items | 204 |
| POST | `/scenarios/{id}/attempts` | Start an attempt (status `ACTIVE`) | 201 |
| GET | `/attempts?scenario_id=&offset=&limit=` | List attempts by id, optionally for one scenario | 200 |
| GET | `/attempts/{id}` | Get one attempt with its rounds | 200 |
| POST | `/attempts/{id}/rounds` | Add your next message as the next round | 201 |
| POST | `/attempts/{id}/fork` | Start a new attempt that branches off at a past round | 201 |
| POST | `/attempts/{id}/close` | End the attempt as `DEAL` (with the agreed values) or `NO_DEAL` | 200 |
| GET | `/attempts/{id}/outcome` | After close: per item, the agreed value, the hidden limit and a verdict | 200 |
| DELETE | `/attempts/{id}` | Delete an attempt, its rounds and agreed values | 204 |

### Fields

| Resource | Field | Rules |
|---|---|---|
| Scenario | `title` | Required, 1–120 characters |
| | `kind` | `JOB_TERMS`, `PURCHASE` or `FREELANCE` |
| | `counterpart` | Required, 1–80 characters, who you negotiate with (e.g. `my manager`) |
| | `context` | Optional, up to 2000 characters, default `""` |
| | `difficulty` | `EASY`, `MEDIUM` (default) or `HARD`. Sets how far toward your target the hidden limit lies. |
| | `items` | 1–6 items, names unique ignoring case |
| | `id`, `created_at` | Set by the server (`created_at` in UTC, ends with `Z`) |
| Item | `name` | Required, 1–60 characters |
| | `unit` | `CURRENCY`, `DAYS`, `HOURS`, `PERCENT` or `COUNT` |
| | `direction` | `MORE` if you want a higher value (a salary), `LESS` if you want a lower one (a price) |
| | `start_value`, `target_value` | Numbers ≥ 0, finite, and at most 100 for `PERCENT`. The target must be strictly better than the start: higher for `MORE`, lower for `LESS`. |
| | `id`, `position` | Set by the server; `position` is 1, 2, … in the order sent |
| Attempt | `status` | `ACTIVE` → `DEAL` or `NO_DEAL`, set by the server |
| | `parent_attempt_id`, `forked_at_round` | Set on a fork, otherwise `null` |
| | `rounds`, `rounds_used`, `max_rounds` | The rounds by number, how many there are, and the cap (always 10) |
| Round | `number` | Set by the server: 1 to 10 |
| | `user_message` | Required, 1–2000 characters |
| | `counterpart_message` | Always `null` in EX1 |
| Fork body | `from_round`, `user_message` | `from_round` from 1 to the parent's number of rounds |
| Close body | `outcome`, `agreed` | `DEAL` needs at least one round and exactly one `{item_id, value}` for every item; `NO_DEAL` needs an empty list or no `agreed`, and is allowed with 0 rounds |

Leading and trailing spaces are removed from text fields, so `"   "` counts as empty. Unknown fields are rejected.

### Examples

These run in order on a **fresh** database. It has the 3 seed scenarios (ids 1–3, items 1–8), so the new scenario gets id 4, its item id 9, and the attempts ids 1 and 2. On an existing database, use the ids returned by the create calls. `-w` prints the HTTP status code after each response.

```bash
# Create a scenario → 201 (no hidden_limit in the answer)
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/scenarios \
  -H 'Content-Type: application/json' \
  -d '{"title":"Logo design","kind":"FREELANCE","counterpart":"the client","difficulty":"MEDIUM","items":[{"name":"Fee","unit":"CURRENCY","direction":"MORE","start_value":2000,"target_value":3000}]}'

# List with paging → 200
curl -sS -w '\nHTTP %{http_code}\n' 'localhost:8000/scenarios?offset=0&limit=10'

# Start an attempt → 201, then two rounds → 201 each (numbers 1 and 2)
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/scenarios/4/attempts
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/1/rounds \
  -H 'Content-Type: application/json' -d '{"user_message":"My fee for this is 3,200."}'
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/1/rounds \
  -H 'Content-Type: application/json' -d '{"user_message":"I can do 2,900 if we keep two revisions."}'

# Fork at round 2: attempt 2 copies round 1 and gets a new round 2 → 201
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/1/fork \
  -H 'Content-Type: application/json' -d '{"from_round":2,"user_message":"3,000 is my floor."}'

# A deal past what the counterpart accepts → 409 with a generic message
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/2/close \
  -H 'Content-Type: application/json' -d '{"outcome":"DEAL","agreed":[{"item_id":9,"value":9000}]}'

# The outcome is hidden while the attempt is ACTIVE → 409
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/attempts/1/outcome

# Close attempt 1 without a deal → 200, then read its outcome → 200 (now with hidden_limit)
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/1/close \
  -H 'Content-Type: application/json' -d '{"outcome":"NO_DEAL"}'
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/attempts/1/outcome

# Attempt 1 has a fork, so it can't be deleted yet → 409; delete the fork first → 204, 204
curl -sS -w '\nHTTP %{http_code}\n' -X DELETE localhost:8000/attempts/1
curl -sS -w 'HTTP %{http_code}\n' -X DELETE localhost:8000/attempts/2
curl -sS -w 'HTTP %{http_code}\n' -X DELETE localhost:8000/attempts/1

# With no attempts left, the scenario can be deleted → 204
curl -sS -w 'HTTP %{http_code}\n' -X DELETE localhost:8000/scenarios/4
```

## Rules you might not expect

| Situation | Status | Example |
|---|---|---|
| The id doesn't exist | **404** | `GET /attempts/999` |
| The id in the path isn't a number | **422** | `GET /scenarios/abc` |
| A target that isn't strictly better than the start | **422** | `MORE` with target 100 and start 100; `LESS` with target 110 and start 100 |
| 0 items, more than 6, or two names that differ only in case | **422** | `"Salary"` and `"salary"` |
| A negative number, `NaN` or `Infinity` | **422** | `"start_value": -1` |
| A `PERCENT` start or target above 100 | **422** | `"target_value": 100.5` (100 is accepted) |
| An unknown field, or a field the client may not set | **422** | `"hidden_limit"`, `"number"` on a round |
| `null` in a PATCH body (leave a field out to keep it unchanged) | **422** | `PATCH /scenarios/1` with `{"title": null}` |
| `from_round` below 1 or above the parent's number of rounds | **422** | Fork from round 4 of a 3-round attempt |
| A `DEAL` without exactly one value per item, or a `NO_DEAL` with values | **422** | One item left out |
| PATCH or DELETE of a scenario that has attempts | **409** | Delete its attempts first. Past attempts must keep meaning the same thing. |
| An 11th round | **409** | `max_rounds` is 10; close the attempt or fork from an earlier round |
| A round on a closed attempt, or closing an attempt twice | **409** | |
| A `DEAL` on an attempt with no rounds | **409** | `"Attempt 1 has no rounds yet; send at least one before agreeing"`. A `NO_DEAL` with no rounds is allowed. |
| A `DEAL` value outside the range from `start_value` to the hidden limit (both included) | **409** | Always `"The counterpart would not agree to these terms."` |
| `/outcome` while the attempt is `ACTIVE` | **409** | Close it first |
| Deleting an attempt that another attempt was forked from | **409** | Delete the fork first |

- **The body is checked first.** An invalid body is a 422 even when the attempt is already closed or the scenario is locked by attempts.
- **422 errors** have `detail` as a list of `{"loc": [...], "msg": "...", "type": "..."}`, where `loc[-1]` is the field. The input is not echoed back. 404 and 409 errors have `detail` as a plain sentence.
- **Round numbers are the server's.** Each new round gets the next number; the client can't choose one.
- **Forking** creates a new `ACTIVE` attempt on the same scenario, so with the same hidden limits. It copies rounds 1 to `from_round − 1` with both messages, then adds round `from_round` with your new message. Its next round is `from_round + 1`. The parent is never changed, and it can be `ACTIVE` or closed.
- **Hidden limits are never returned before close.** No scenario, attempt or round response contains `hidden_limit`; only `/outcome` does, and only after close. If the limit were visible, practising against it would be pointless.
- **Hidden limits keep practice meaningful, but they are not a security boundary against the user.** The refused-deal error is the same sentence every time and never names an item. Still, in EX1 the client declares the agreed values itself, so retrying a close with different values can narrow a limit down, and closing with `NO_DEAL` reveals every limit of the scenario on `/outcome`. Forks share their scenario's limits, so from then on the limits are known for every attempt on that scenario.
- **Changing `items` or `difficulty` redraws the hidden limits.** Changing only the title, kind, counterpart or context keeps them.
- **Outcome per item:** `REACHED_TARGET` if the agreed value is at least as good as your target, `MAXED_OUT` if it equals the hidden limit, `LEFT_ON_TABLE` otherwise, `NO_DEAL` if there was no deal. `gap_to_limit` is the distance to the limit for `LEFT_ON_TABLE`, 0 for `REACHED_TARGET` and `MAXED_OUT`, and `null` for `NO_DEAL`. `target_was_reachable` says whether the limit was at least as good as your target.
- **Seed behaviour.** Every start adds the 3 seed scenarios whose title is missing. A seed that was deleted or renamed comes back on the next start, with the same hidden limits as before: they are drawn from `random.Random(42)`, so the demo is the same on every machine. Don't use the seeds for checks that edit or delete.

## Design decisions

- **The code enforces; nothing else decides.** Hidden limits, the 10-round cap, round numbers, which agreements are possible and every verdict are computed by the backend from stored numbers.
- **The AI will only propose (EX3).** The AI service will write the counterpart's replies. It will have no database access and cannot accept or refuse a deal: the backend checks every agreement against the hidden limits.
- **History is append-only; forks replace edits.** There is no PATCH or DELETE for a single round. To try a different answer, you fork, so every past attempt stays exactly as it happened.
- **Limits are secret until close.** They are left out of every response schema except the outcome, and the refused-deal error never depends on them.
- **From EX3, a deal must be one the counterpart offered.** A `DEAL` may only accept the counterpart's latest proposed values stored on the server, so you can't declare a deal the counterpart never offered.
- **Known limitation: hidden limits are simulation values.** They are drawn at random within a range set by the difficulty. They are not a prediction of what your real manager, seller or client would accept.

## Project layout

```
.
├── README.md
├── .env.example                # DATABASE_URL
├── CLAUDE.md                   # working rules for the coding assistant
├── proposal.md                 # full project proposal
├── frontend/                   # EX2 Streamlit page of the Socratic app; to be rebuilt
└── backend/
    ├── Dockerfile              # python:3.14-slim, uv 0.13.6, non-root uid 10001, healthcheck
    ├── .dockerignore
    ├── pyproject.toml          # dependencies, pytest and ruff settings
    ├── uv.lock                 # exact locked versions
    ├── app/
    │   ├── main.py             # app factory, startup (tables + seed), /health, 422 format
    │   ├── db.py               # DATABASE_URL, engine, foreign keys on, DB session dependency
    │   ├── models.py           # enums, tables, request schemas, public schemas
    │   ├── limits.py           # hidden-limit generator and verdicts (pure functions)
    │   ├── seed.py             # the 3 seed scenarios
    │   └── routers/
    │       ├── scenarios.py    # scenario CRUD, limit drawing
    │       └── attempts.py     # attempts, rounds, fork, close, outcome
    └── tests/
        ├── conftest.py         # in-memory app fixture with a seeded Random
        ├── test_models.py      # schemas and table constraints
        ├── test_limits.py      # limit generation and verdicts, MORE and LESS
        ├── test_scenarios.py   # scenario API, no-leak checks
        ├── test_attempts.py    # rounds, cap, fork, close, outcome, delete
        └── test_persistence.py # restart, seed, DATABASE_URL and foreign-key tests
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

**Tools:** Claude Code wrote the negotiation backend, its tests, the Docker changes, this README and `proposal.md` from my work orders.
Claude chat (claude.ai) helped me decide on the pivot: it reviewed the negotiation idea against the EASS requirements on the course site, helped design the product flow, wrote the work orders I gave Claude Code, and reviewed the code, tests, README and proposal before I committed. Its review found a stale API contract in `CLAUDE.md`, a wrong section 9 in `proposal.md`, two AI tasks missing from the proposal, and a README claim that the generic close error stops anyone from finding a hidden limit (it doesn't); Task 6 fixed all four.

**Method: one work order per step.** Each work order named the outcome, the only files that could change, the non-goals, the commands that verify it and when to stop and ask. The steps: (0) tag `main` as `socratic-final` and branch to `pivot/negotiation`; (1) domain models and the hidden-limit generator; (2) scenario CRUD and the seed; (3) attempts, rounds, forks, close and outcome; (4) persistence tests, warnings as errors, a mutation check and Docker; (5) this documentation; (6) fixes from that review: the `CLAUDE.md` contract, `PERCENT` values capped at 100, no `DEAL` before the first round, and the README and proposal corrections. `CLAUDE.md` adds standing rules: no commits, never edit a test to make it pass, stop when a task needs a file it doesn't list.

**Where the work stopped or changed course:**
- Task 3 needed `app/models.py`, which its work order didn't list. Claude Code asked first, and I approved the change.
- A Task 2 test asserted that `hidden_limit` never appears in `/openapi.json`. Task 3 made `/outcome` return it on purpose, so the test failed. Claude Code stopped instead of editing it, and in Task 4 the test was narrowed to "only `OutcomePublic` has it, and only `/outcome` returns it".
- The Task 2 tests found that a `NaN` or `Infinity` in a request gave a 500, because FastAPI's default 422 echoes the input and cannot encode it as JSON. The 422 handler now returns only `loc`, `msg` and `type`.

**My own decisions:**
- I chose to pivot from the Socratic app to negotiation training, and to keep the repository name.
- I rejected a salary-only product and asked for three scenario kinds (job terms, a purchase, freelance), so more people have a reason to use it.
- Forking from a past round ("what if I had answered differently") was my idea.
- I rejected a numeric score in favour of feedback per item, grounded in numbers the code computes.
- I rejected sharing by email in favour of a share link (planned, not built).
- I asked for the conversation to feel like a normal chat, with the structure kept behind it.
- I kept the old `frontend/` folder for now instead of deleting it, to reuse its setup in EX2.

**How it was checked** (backend, on 2026-11-20, macOS, Python 3.14, uncommitted work on `pivot/negotiation`):
- `uv run pytest`: 344 passed, with every warning turned into an error. `uv run ruff check .` and `uv run ruff format --check .`: clean.
- Mutation check: changing the `commit()` that saves a new round to `flush()` made `test_data_survives_restart` fail (`assert 422 == 201`, at the fork step, because the rounds were never saved). With `commit()` restored, it passed.
- Docker: built `negotiation-backend`, ran it with the `backend-data` volume, created a scenario, removed the container, started a new one on the same volume, and the scenario was still listed. `docker exec backend id` printed `uid=10001(appuser)`.

**What I re-ran myself** (on 2026-11-20, before committing, from `backend/`): `uv run pytest` (344 passed), `uv run ruff check .` (All checks passed!) and `uv run ruff format --check .` (16 files already formatted).

**Earlier work:** the AI-use notes for the Socratic app, submitted as EX1 and EX2, are in the README at tag [`socratic-final`](https://github.com/EASS-PART-A-2026-X/socratic-mind/blob/socratic-final/README.md#ai-use-note).