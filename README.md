# Agora Mind

**Confidence starts with a conversation**

Agora Mind is an interactive negotiation learning platform designed to help people develop practical negotiation skills, build confidence, and navigate challenging conversations through realistic simulations and guided practice.

Practise in a supportive environment, learn from your decisions, and improve at your own pace.

### Our mission

Make negotiation a learnable and approachable skill for everyone, especially people who struggle with expressing their needs, setting boundaries, or navigating difficult conversations.

Originally a Socratic critical-thinking app; pivoted in Nov 2026 to negotiation training.
<!-- TODO: add "with the instructor's approval" to the line above only after the approval is confirmed. -->

> **EX2 scope: the backend (FastAPI) and the frontend (Streamlit), run together with Docker Compose.** The AI service, deployment and PostHog analytics come in later exercises. Until the AI service exists (EX3), a **scripted counterpart** in the backend answers every round: a short scripted reply (`counterpart_message`) and an offer for every item (`counterpart_offer`). It replies to range or budget questions with its current offer and concedes on a fixed schedule (see [Rules you might not expect](#rules-you-might-not-expect)).
>
> **The product in three steps:** prepare (your goal, your floor, your arguments, the other side), practise in a chat against the counterpart, and see the outcome, with where their line really was. The last state of the earlier Socratic app is tagged `socratic-final`.

To rehearse an existing negotiation, open it from the sidebar and select **Start practice chat**. The practice introduction shows how to redo a round in a separate chat and find the original in your history. Choose **Enter practice chat**, then type an opening message or select **Ask for my target** to send a request using your saved target values. The chat shows your starting values, targets and their latest offer. **Use this draft** puts an example in the message box so you can edit it before sending. Each reply indicates whether the offer improved, held, worsened, or moved in both directions across terms. Use **Find a message** to jump to a past round. Suggested replies already sent in the current conversation disappear from the list.

## Contents

- [Prerequisites](#prerequisites)
- [Get the code](#get-the-code)
- [Why this frontend](#why-this-frontend)
- [Branding assets](#branding-assets)
- [Run with Docker Compose](#run-with-docker-compose)
- [Run locally](#run-locally)
- [Latest test results](#latest-test-results)
- [Test the backend](#test-the-backend)
- [Test the frontend](#test-the-frontend)
- [Manual checks](#manual-checks)
- [Run the backend alone in Docker](#run-the-backend-alone-in-docker)
- [Configuration](#configuration)
- [API](#api)
- [Where the CRUD is](#where-the-crud-is)
- [Rules you might not expect](#rules-you-might-not-expect)
- [Design decisions](#design-decisions)
- [Project layout](#project-layout)
- [Open-source contributions](#open-source-contributions)
- [AI-use note](#ai-use-note)

## Prerequisites

| Tool | Used for | Install |
|---|---|---|
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python, dependencies, running the services and tests locally | `brew install uv` or `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [Docker](https://docs.docker.com/get-docker/) with Compose v2 | Running both services together (Docker Desktop must be **running**) | Docker Desktop or Docker Engine with the Compose plugin |
| git, curl | Cloning and calling the API | Usually preinstalled on macOS and Linux |

You do not need to install Python yourself. The backend needs Python 3.12 or newer and the frontend 3.14 or newer; `uv sync` downloads a suitable version if none is installed. Both Docker images use Python 3.14. The browser test also needs Chromium for Playwright, once: `uv run playwright install chromium` (from `frontend/`).

## Get the code

```bash
git clone -b pivot/negotiation https://github.com/EASS-PART-A-2026-X/agora-mind.git
cd agora-mind
```

Existing checkouts can update the remote from the repository root:

```bash
git remote set-url origin https://github.com/EASS-PART-A-2026-X/agora-mind.git
```

Each command block below says which folder it runs from: the repo root, `backend/` or `frontend/`.

## Why this frontend

- **The need: preparing and practising a negotiation should feel like a conversation, not a form.** Streamlit has chat elements (`st.chat_message`, `st.chat_input`), dialogs, pills and popovers built in, so the set-up chat, the practice chat, "Try a different answer here", your arguments as quick replies and the suggested tactics are a few lines of Python each, in the same language as the backend, with no JavaScript build.
- **The cost: Streamlit reruns the whole script on every click, and its look has limits.** Every screen re-reads its data from the backend on each interaction (the sidebar asks for one summary per negotiation), a dialog only stays open if the page keeps a flag in `st.session_state`, a pill that sends a message must clear itself in a callback so a rerun can't send it twice, and which screen is open has to live in the URL's query parameters (`?scenario=4`, `?attempt=12`) so a reload keeps it. The design is the theme plus one static CSS string; the bars and the readiness ring are small HTML built only from numbers, because Streamlit has no widget for them.

## Branding assets

- Horizontal logo for [light backgrounds](frontend/static/branding/logo-light.svg) or [dark backgrounds](frontend/static/branding/logo-dark.svg). Both SVGs have transparent backgrounds.
- [Compact wordmark](frontend/static/branding/logo-compact.svg), [standalone symbol](frontend/static/branding/mark.svg), [symbol for dark backgrounds](frontend/static/branding/mark-dark.svg), and [favicon](frontend/static/branding/favicon.svg).

## Run with Docker Compose

The quickest way to run everything. From the repo root:

```bash
docker compose up --build -d   # build both images, start the backend, then the frontend
docker compose ps              # both services "healthy" (the frontend after about 30 s)
docker compose up -d --wait    # or: wait until both are healthy
```

Open **http://localhost:8501**. The backend's API docs are at http://localhost:8000/docs. Both ports are bound to this machine only.

```bash
docker compose down            # stop and remove both containers; the data is kept
docker compose up -d           # start again: your negotiations are still there
docker compose down -v         # only if you want to delete the data too
```

- The frontend waits until the backend is healthy (`depends_on` with `condition: service_healthy`).
- Inside Compose the frontend reaches the backend at `http://backend:8000`, its service name; `compose.yaml` sets `BACKEND_URL` to that.
- The default Compose project keeps the legacy name `socratic-mind` so existing installations keep using the same containers and `socratic-mind_backend-data` volume after the rebrand. Renaming the checkout or rebuilding preserves your SQLite database. `docker compose down` keeps the volume, and `down -v` deletes it.
- Both containers run as a non-root user: `docker compose exec frontend id` prints `uid=10001(appuser)`.

## Run locally

Two terminals, without Docker. Stop Compose first (`docker compose down`): it uses the same ports.

```bash
# Terminal 1, from backend/: the API on http://127.0.0.1:8000
uv sync
uv run uvicorn app.main:app --reload
```

```bash
# Terminal 2, from frontend/: the page on http://localhost:8501
uv sync
uv run streamlit run streamlit_app.py
```

On its first start the backend creates `backend/data/app.db` and adds 3 example scenarios, one of each kind. Restarting doesn't duplicate them.

The frontend finds the backend through the environment variable **`BACKEND_URL`**, default `http://localhost:8000`, so the local setup needs nothing. To point it elsewhere: `BACKEND_URL=http://127.0.0.1:9000 uv run streamlit run streamlit_app.py`.

## Latest test results

Codex ran the suites on 26 November 2026. Chromium used the isolated Docker Compose stack on port 8601.

| Suite | Total | Passed | Failed |
|---|---:|---:|---:|
| Backend pytest | 624 | 624 | 0 |
| Frontend pytest | 210 | 197 | 13 |
| Playwright with Chromium | 4 | 2 | 2 |
| **Total** | **838** | **823** | **15** |

The 13 failing frontend tests target the previous profile avatar and upload controls. The two failing Chromium tests expect the old upload control and home backgrounds. The negotiation round trip and the mobile editor passed in Chromium. Separate browser checks verified the Agora Mind wordmark, favicon and navigation at 360, 390, 768, 1024 and 1440 pixels in both color modes.

## Test the backend

From `backend/`:

```bash
uv run pytest                 # 624 tests
uv run ruff check .           # lint
uv run ruff format --check .  # formatting
```

The tests don't need the server running. Most use their own in-memory SQLite database, so they never touch `data/app.db` or the Docker volume. The tests that need a real file (restart, `DATABASE_URL`, seed, foreign keys) use temporary SQLite files that pytest deletes afterwards. Any warning fails the run (`filterwarnings = ["error"]`).

## Test the frontend

From `frontend/`:

```bash
uv run pytest                 # 210 tests; no backend needed
uv run ruff check .           # lint
uv run ruff format --check .  # formatting
grep -nE "httpx|sqlmodel|sqlite|st\.connection" streamlit_app.py   # prints nothing
```

- `tests/test_app.py` (133 tests) runs the page in-process with Streamlit's `AppTest`, against a fake backend made with `respx`. It drives the set-up chat (questions in order, a re-ask on a non-number, "18k" read as 18,000, the exact scenario JSON with `walk_away_value`, a 422 said in words that sends you back to the question), adds, edits and deletes arguments, checks that the room's steps and the locked Edit fields follow the backend's summary, that arguments become pills in the chat and send their text, the exact bodies of a round, a fork, accept and walk away, "+N this round" and "no move yet", "rounds left" from round 8, the reveal's hollow dot only for a fork whose parent is closed, a lost reply, the unsent text shown back, that no item name is ever inside the bars' HTML, and the tries tree (order, "from Try P, round R", "You tried instead:", and `/outcome` called only for closed tries), bar labels (equal values share one label, close ones go on another line, no row holds two labels closer than 22%), and that "Accept this offer" only appears once there is an offer. Since R5 and R6 it also covers the whole-card click, the steps with their why lines, that bars carry no ring or handle and at most one 10px dot, "Other…" kinds and units with earlier labels as pills, "Did you mean", the `/items/check` re-ask, avatars from the profile, the profile save and upload errors, the "Example" pill, that "Next up" skips examples, and Undo in the set-up chat. Since R8: the draft kept after every answer (and "Continue your draft or start over?", the sidebar's "Draft: …", Undo back to none, a set-up too long to keep), Discard, "Create and start practising" with the coach's tip, the item suggestions by kind, "Other" then the label (and Undo back through both), the practice level and its copy at another level, the picture tiles (saved on click, ×, the "+" upload, its 422 and 409), the compact track strip and the chat-first order, and that no bar holds any text (its words are a legend row; a custom unit's label never reaches HTML).
- `tests/test_api.py` (76 tests) checks `api.py` alone: exact bodies, the timeout on every call, reading lists page by page, every error sentence, the argument, label, item-check, profile, picture, draft and copy calls, `fit_draft`, `closest_label`, initials, and the date helpers.
- `tests/test_boundary.py` (1 test) checks that `streamlit_app.py` imports only `api`, `streamlit` and `string`.

The first Chromium test runs a full negotiation flow with a unique title each run: set up a negotiation through the chat (with a floor, a pencil change, and the sidebar's "Draft: …" entry), "Create and start practising" (the first try opens with the coach's tip), check the readiness steps in the room, copy the negotiation at Hard with "Practise at another level", select "Start practice chat", enter through the illustrated notice, add two arguments inside the chat, send an argument pill and a typed message, reload and check that the sent argument is gone from the suggestions, branch from round 1, accept in the first try and see "Revealed: where their line was", open the copy's room again by its card on the Overview and see both tries, then delete everything it created (both negotiations and their tries).

The full-flow test also checks that the draft-discard message is readable in dark mode. The second test clicks the profile chevron directly and checks the picture picker, upload and removal confirmation. The third checks that color mode changes the home banner and survives navigation and reload. The fourth checks the collapsed sidebar, editor contrast, term tabs, and that **Save changes** stays visible while scrolling and closes the editor even when nothing changed.

**The browser tests use an isolated stack.** [`compose.e2e.yaml`](compose.e2e.yaml) gives the backend a throwaway database (an in-memory `tmpfs` at `/app/data`) and other host ports (backend 8100, frontend 8601), and the project name `agora-e2e` keeps its containers and network apart from the default `socratic-mind` project, so both can run at once. The tests refuse to start unless `--base-url` points at port 8601.

```bash
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml up --build -d --wait   # repo root
uv run pytest e2e --base-url http://localhost:8601                                        # frontend/: 4 tests
docker compose -p agora-e2e down -v                                                    # repo root: removes it all
```

## Manual checks

These run against the e2e stack too, so nothing you try lands in your own negotiations. From the repo root:

```bash
E2E="docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml"
$E2E up --build -d --wait      # then open http://localhost:8601
```

1. **Backend down.** Run `$E2E stop backend` and reload the page. It shows "Can't reach the backend at http://backend:8000. Start it, then reload this page." and nothing else, no traceback. Run `$E2E start backend`, wait until `$E2E ps` says healthy, and reload: the page is back.
2. **A 422 in words.** In New negotiation, answer the set-up chat with an item that you want More of, now 100, aiming for 150, and a floor of 90 (below where you are now). Right after the floor, the page asks the backend (`POST /items/check`): the coach says "Your floor should be between what you have now (100) and your target (150)." and asks the floor question again. Answer 120 and the chat goes on. "Undo" under your latest answer takes back one answer at a time.
3. **A lost reply.** Run `$E2E pause backend`: requests now reach it but get no answer. Reload the page: after the 10-second timeout it says "The backend took too long to answer. Reload the page to try again." (the page reads `/health` first, so a reload hits this read). If the backend stops answering after a message was sent, the chat says "Your message may have been saved. Reload the page to check before sending it again." and shows your text back under "Your unsent message"; that case is covered by `test_a_lost_reply_says_the_message_may_have_been_saved`, because it can't be timed by hand. Run `$E2E unpause backend` afterwards and wait until it is healthy again: a health check that ran during the pause can leave it "unhealthy" for up to 30 seconds (`$E2E restart backend` clears it at once).

When you are done: `docker compose -p agora-e2e down -v` removes the e2e stack and everything it held.

### Check that data survives `docker compose down`

This check needs a database that survives, so it can't use the e2e stack's `tmpfs`; it uses its own project, `agora-check`, whose volume `agora-check_backend-data` is not yours. It uses ports 8000 and 8501, so stop the default stack first (`docker compose down`; your data is kept).

```bash
docker compose -p agora-check up --build -d --wait

# 1. Create a clearly named record and keep its id
ID=$(curl -sS -X POST localhost:8000/scenarios -H 'Content-Type: application/json' \
  -d '{"title":"Persistence check (delete me)","kind":"FREELANCE","counterpart":"the client","items":[{"name":"Day rate","unit":"CURRENCY","direction":"MORE","start_value":1200,"target_value":1500,"walk_away_value":1300}]}' \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["id"])')

# 2. Remove both containers (the volume stays), then start again
docker compose -p agora-check down
docker compose -p agora-check up -d --wait

# 3. The record is still there
curl -sS localhost:8000/scenarios/$ID          # "title":"Persistence check (delete me)"

# 4. Delete it, then remove the check's project and its volume
curl -sS -o /dev/null -w '%{http_code}\n' -X DELETE localhost:8000/scenarios/$ID   # 204
docker compose -p agora-check down -v
```

## Run the backend alone in Docker

The backend image on its own, without Compose (from `backend/`). Its volume `backend-data` is separate from the Compose volume `socratic-mind_backend-data`, so the two keep separate databases.

> Local, Compose and this container all use port 8000. **Stop the others first** (Ctrl+C for a local server, `docker compose down` for Compose).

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

The SQLite file lives in the named volume `backend-data` (this container's own volume, not the Compose project's `socratic-mind_backend-data`), not in the container. Removing the container doesn't remove the volume. The check uses a clearly named record and deletes it at the end.

```bash
# 1. Create a clearly named record and keep its id
ID=$(curl -sS -X POST localhost:8000/scenarios -H 'Content-Type: application/json' \
  -d '{"title":"Persistence check (delete me)","kind":"FREELANCE","counterpart":"the client","items":[{"name":"Day rate","unit":"CURRENCY","direction":"MORE","start_value":1200,"target_value":1500,"walk_away_value":1300}]}' \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["id"])')

# 2. Remove the container completely, then start a new one with the same volume
docker rm -f backend
docker run -d --name backend -p 127.0.0.1:8000:8000 -v backend-data:/app/data negotiation-backend

# 3. The record is still there
curl -sS --retry 10 --retry-all-errors --retry-delay 1 localhost:8000/scenarios/$ID

# 4. Delete it
curl -sS -o /dev/null -w '%{http_code}\n' -X DELETE localhost:8000/scenarios/$ID   # 204
```

### Clean up

```bash
docker rm -f backend             # stop and remove the container (data is kept)
docker volume rm backend-data    # delete the data permanently
```

## Configuration

Each service has one setting, read from the **environment** only. Neither loads a `.env` file by itself. [`.env.example`](.env.example) at the repo root shows both variables and their defaults. `compose.yaml` holds no secrets.

### BACKEND_URL (frontend)

Where the frontend finds the backend. Only `frontend/api.py` reads it.

| Where | Value |
|---|---|
| Local (default in the code) | `http://localhost:8000` |
| Docker Compose (set in `compose.yaml`) | `http://backend:8000`, the backend's service name on the Compose network |

### DATABASE_URL (backend)

`DATABASE_URL` is a SQLAlchemy database URL that tells the backend where to store its data. The app creates the folder for a SQLite file if it doesn't exist.

| Where | Value | Database file |
|---|---|---|
| Local (default in the code) | `sqlite:///data/app.db` | `backend/data/app.db`. The path is relative to the folder you start the app from, so start it from `backend/`. |
| Docker (set in the Dockerfile) | `sqlite:////app/data/app.db` | `/app/data/app.db`, inside the volume (`socratic-mind_backend-data` with Compose). Four slashes means an absolute path. |

To use `.env.example` for a local backend (from `backend/`):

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
| GET | `/scenarios?offset=&limit=` | List scenarios, newest first (`offset` ≥ 0, default 0; `limit` 1–100, default 50) | 200 |
| GET | `/scenarios/{id}` | Get one scenario with its items | 200 |
| PATCH | `/scenarios/{id}` | Change some fields; `items` replaces the whole list | 200 |
| DELETE | `/scenarios/{id}` | Delete a scenario, its items and its arguments. Add `?include_attempts=true` to also delete its practice history | 204 |
| GET | `/scenarios/{id}/summary` | Preparation progress and the best agreed value per item, computed by the backend | 200 |
| POST | `/scenarios/{id}/copy` | The same negotiation (fields, items, arguments) at another `difficulty`, with new hidden limits and no tries; titled "<title> (<Level>)" | 201 |
| POST | `/scenarios/{id}/arguments` | Add an argument (at most 10 per scenario) | 201 |
| GET | `/scenarios/{id}/arguments` | The scenario's arguments, `LEAD` first, then by position | 200 |
| PATCH | `/arguments/{id}` | Change an argument's `text` and/or `priority` | 200 |
| DELETE | `/arguments/{id}` | Delete an argument | 204 |
| POST | `/scenarios/{id}/attempts` | Start an attempt (status `ACTIVE`) | 201 |
| GET | `/attempts?scenario_id=&offset=&limit=` | List attempts by id, optionally for one scenario | 200 |
| GET | `/attempts/{id}` | Get one attempt with its rounds | 200 |
| POST | `/attempts/{id}/rounds` | Add your next message as the next round; the answer includes the counterpart's reply and offer | 201 |
| POST | `/attempts/{id}/fork` | Start a new attempt that branches off at a past round | 201 |
| POST | `/attempts/{id}/close` | End the attempt as `DEAL` (accepting the counterpart's latest offer) or `NO_DEAL` | 200 |
| GET | `/attempts/{id}/outcome` | After close: per item, the agreed value, the hidden limit and a verdict | 200 |
| DELETE | `/attempts/{id}` | Delete an attempt, its rounds with their offers, and its agreed values | 204 |
| POST | `/items/check` | Check one item (same body as an item in a scenario) before creating anything; `{"ok": true}` or a 422 in plain sentences | 200 |
| GET | `/labels` | The `kind_label`s and `unit_label`s already in use, for suggestions | 200 |
| GET | `/profile` | Your profile: `display_name`, `avatar` (`preset-1` … `preset-8` or `image:<id>`), `updated_at` | 200 |
| PATCH | `/profile` | Change `display_name` and/or `avatar` | 200 |
| POST | `/profile/images` | Upload a picture (multipart field `file`, PNG or JPEG, at most 300 KB, at most 12 pictures); choose it with `PATCH /profile` | 201 |
| GET | `/profile/images` | Your pictures (`id`, `created_at`) by id | 200 |
| GET | `/profile/images/{id}` | One picture as `image/png` or `image/jpeg` | 200 |
| DELETE | `/profile/images/{id}` | Delete a picture; if it was your avatar, `preset-1` is | 204 |
| GET | `/draft` | The set-up chat's saved state, or 404 if there is none | 200 |
| PUT | `/draft` | Save the set-up chat's state (`{"state": {...}}`, at most 20 KB), replacing the draft | 200 |
| DELETE | `/draft` | Delete the draft | 204 |

### Fields

| Resource | Field | Rules |
|---|---|---|
| Scenario | `title` | Required, 1–120 characters |
| | `kind` | `JOB_TERMS`, `PURCHASE`, `FREELANCE` or `OTHER` |
| | `kind_label` | Your own name for the kind, 1–30 characters, required when `kind` is `OTHER` and empty (`""`, the default) otherwise. In a PATCH it is checked against the kind the scenario will have; changing `kind` away from `OTHER` without sending it clears it. It may change after attempts. |
| | `counterpart` | Required, 1–80 characters, who you negotiate with (e.g. `my manager`) |
| | `context` | Optional, up to 2000 characters, default `""` |
| | `difficulty` | `EASY`, `MEDIUM` (default) or `HARD`. Sets how far toward your target the hidden limit lies. |
| | `items` | 1–6 items, names unique ignoring case |
| | `meeting_at` | Optional date and time of the real meeting. A time without a zone is taken as UTC; any other zone is converted. Returned in UTC, ending with `Z`. In a PATCH, `null` clears it. |
| | `counterpart_role` | Optional, up to 80 characters, default `""` (e.g. `Head of sales`) |
| | `counterpart_traits` | Optional list of 0–5 short traits, each 1–30 characters, unique ignoring case, default `[]` |
| | `is_example` | Set by the server: `true` only for the examples added on first start. A client can't send it (422). |
| | `id`, `created_at` | Set by the server (`created_at` in UTC, ends with `Z`) |
| Item | `name` | Required, 1–60 characters |
| | `unit` | `CURRENCY`, `DAYS`, `HOURS`, `PERCENT`, `COUNT` or `CUSTOM` |
| | `unit_label` | What a `CUSTOM` unit counts (e.g. `sessions`), 1–20 characters, required for `CUSTOM` and empty (`""`, the default) otherwise |
| | `direction` | `MORE` if you want a higher value (a salary), `LESS` if you want a lower one (a price) |
| | `start_value`, `target_value` | Numbers ≥ 0, finite, and at most 100 for `PERCENT`. The target must be strictly better than the start: higher for `MORE`, lower for `LESS`. |
| | `walk_away_value` | Required: your floor, the worst value you would still accept. It must lie between `start_value` and `target_value`, both included. It never changes the hidden limit. |
| | `id`, `position` | Set by the server; `position` is 1, 2, … in the order sent |
| Attempt | `status` | `ACTIVE` → `DEAL` or `NO_DEAL`, set by the server |
| | `parent_attempt_id`, `forked_at_round` | Set on a fork, otherwise `null` |
| | `rounds`, `rounds_used`, `max_rounds` | The rounds by number, how many there are, and the cap (always 10) |
| Round | `number` | Set by the server: 1 to 10 |
| | `user_message` | Required, 1–2000 characters |
| | `counterpart_message` | Set by the server: the counterpart's reply, one or two sentences (scripted until EX3) |
| | `counterpart_offer` | Set by the server: a list of `{item_id, value, above_floor}`, one per item, in item `position` order. `above_floor` says whether the value is at least as good as your `walk_away_value`. |
| Fork body | `from_round`, `user_message` | `from_round` from 1 to the parent's number of rounds |
| Argument | `text` | Required, 1–300 characters |
| | `priority` | `LEAD` (open with it) or `BACKUP` (default) |
| | `id`, `scenario_id`, `position`, `created_at` | Set by the server; `position` is 1, 2, … in the order added |
| Profile | `display_name` | 1–40 characters, default `"You"` |
| | `avatar` | One of the 8 presets `preset-1` … `preset-8` (default `preset-1`), or `image:<id>` for an uploaded picture (409 if there is no such picture) |
| | `updated_at` | Set by the server. Switching to a preset keeps the pictures. |
| Picture upload | `file` | PNG or JPEG by its first bytes, at most 300 KB; at most 12 pictures (409 at the 13th) |
| Draft body | `state` | A JSON object, at most 20 KB as compact UTF-8 JSON; stored as sent |
| Copy body | `difficulty` | `EASY`, `MEDIUM` or `HARD`, nothing else |
| Close body | `outcome` | `DEAL` or `NO_DEAL`, nothing else. A `DEAL` accepts the latest round's `counterpart_offer`, so it needs at least one round. `NO_DEAL` is allowed with 0 rounds. |

Leading and trailing spaces are removed from text fields, so `"   "` counts as empty. Unknown fields are rejected.

### Examples

These run in order on a **fresh** database. It has the 3 seed scenarios (ids 1–3, items 1–8, arguments 1–8), so the new scenario gets id 4, its item id 9, its argument id 9, and the attempts ids 1 and 2. On an existing database, use the ids returned by the create calls. `-w` prints the HTTP status code after each response.

```bash
# Create a scenario → 201 (no hidden_limit in the answer)
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/scenarios \
  -H 'Content-Type: application/json' \
  -d '{"title":"Logo design","kind":"FREELANCE","counterpart":"the client","difficulty":"MEDIUM","counterpart_role":"Marketing lead","items":[{"name":"Fee","unit":"CURRENCY","direction":"MORE","start_value":2000,"target_value":3000,"walk_away_value":2400}]}'

# Add an argument → 201; list them (LEAD first) → 200
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/scenarios/4/arguments \
  -H 'Content-Type: application/json' -d '{"text":"Two similar logos I made won awards.","priority":"LEAD"}'
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/scenarios/4/arguments

# List with paging → 200
curl -sS -w '\nHTTP %{http_code}\n' 'localhost:8000/scenarios?offset=0&limit=10'

# Start an attempt → 201, then two rounds → 201 each (numbers 1 and 2)
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/scenarios/4/attempts
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/1/rounds \
  -H 'Content-Type: application/json' -d '{"user_message":"My fee for this is 3,200."}'
# {"id":1,"attempt_id":1,"number":1,"user_message":"My fee for this is 3,200.",
#  "counterpart_message":"Thanks for raising this. Where I stand today: Fee 2,000.",
#  "counterpart_offer":[{"item_id":9,"value":2000.0,"above_floor":false}],"created_at":"…Z"}
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/1/rounds \
  -H 'Content-Type: application/json' -d '{"user_message":"I can do 2,900 if we keep two revisions."}'
# "counterpart_message":"I hear you, and I can move a little. My offer is Fee 2,180."
# (the number depends on the hidden limit drawn for your scenario)

# Fork at round 2: attempt 2 copies round 1 (with its offer) and gets a new round 2 → 201
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/1/fork \
  -H 'Content-Type: application/json' -d '{"from_round":2,"user_message":"3,000 is my floor."}'

# You can't name your own terms: "agreed" in the close body → 422
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/2/close \
  -H 'Content-Type: application/json' -d '{"outcome":"DEAL","agreed":[{"item_id":9,"value":9000}]}'

# A DEAL accepts the counterpart's latest offer (round 2 of attempt 2) → 200
curl -sS -w '\nHTTP %{http_code}\n' -X POST localhost:8000/attempts/2/close \
  -H 'Content-Type: application/json' -d '{"outcome":"DEAL"}'
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/attempts/2/outcome
# [{"item_id":9,"name":"Fee",…,"walk_away_value":2400.0,"agreed":2180.0,"above_floor":false,
#   "hidden_limit":…,"verdict":"LEFT_ON_TABLE",…}]

# The summary: tries, the best value per item, and which preparation steps are done → 200
curl -sS -w '\nHTTP %{http_code}\n' localhost:8000/scenarios/4/summary
# {"tries":2,"closed_tries":1,"argument_count":1,"best":[{"item_id":9,"value":2180.0,"above_floor":false}],
#  "steps":{"date_set":false,"arguments":true,"practised":true,"closed_above_floor":false},"ready_steps":2}
#  (the value depends on the hidden limit; round 2 is always below the floor of 2,400 here)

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

# With no attempts left, the scenario can be deleted (its arguments go with it) → 204
curl -sS -w 'HTTP %{http_code}\n' -X DELETE localhost:8000/scenarios/4
```

## Where the CRUD is

Every resource the backend stores, what creates, reads, changes and deletes it, and where you do that in the page.

| Resource | Create | Read | Update | Delete | Where in the UI |
|---|---|---|---|---|---|
| Scenarios (negotiations) | `POST /scenarios`, `POST /scenarios/{id}/copy` | `GET /scenarios`, `GET /scenarios/{id}`, `GET /scenarios/{id}/summary` | `PATCH /scenarios/{id}` | `DELETE /scenarios/{id}` | Created by "Create and start practising" at the end of New negotiation, or as a copy by "Practise at another level" in the room. Listed in the sidebar and on the Overview (newest first); one is read in the room. Edit the details in the room. After practice starts, use "Make an editable copy" in the Edit dialog to change the type, difficulty or numbers in a new negotiation. Use "Delete negotiation" on an Overview card or in the room, then confirm to remove the negotiation and its practice history. |
| Arguments | `POST /scenarios/{id}/arguments` | `GET /scenarios/{id}/arguments` | `PATCH /arguments/{id}` | `DELETE /arguments/{id}` | Open "Manage saved arguments" in the practice chat, select "New argument", and choose "Add argument" or "Cancel". Use "Edit argument" to edit or delete a saved point. Saved arguments appear as chat suggestions. Messages already sent stay in the conversation. |
| Tries (attempts, with their rounds) | `POST /scenarios/{id}/attempts`, `POST /attempts/{id}/fork`, `POST /attempts/{id}/rounds` (a round) | `GET /attempts?scenario_id=`, `GET /attempts/{id}`, `GET /attempts/{id}/outcome` | `POST /attempts/{id}/close` (the status) | `DELETE /attempts/{id}` | Started by "Start practice chat" (room), "Practise now" (Overview), "Practise again" (outcome) and "Create and start practising"; branched by "Try a different answer here". Each message you send adds a round. Closed by "Walk away" or "Accept this offer" in the bar above the input. Read in the room's "Your tries", the practice chat, the outcome and the tries tree. Deleted by "Delete this try" on the outcome. Rounds are never changed or deleted on their own. |
| Profile | created on first read | `GET /profile` | `PATCH /profile` | — (one row) | The account row at the bottom of the sidebar: the display name saves on Enter or when you leave the field; clicking a picture tile saves it as your avatar. |
| Profile pictures | `POST /profile/images` | `GET /profile/images`, `GET /profile/images/{id}` | — (a picture never changes; upload another) | `DELETE /profile/images/{id}` | In the same popover, the centered "+" tile uploads and selects a picture. The × opens a confirmation with "Keep picture" and "Remove picture". Your chat avatar uses the selected picture. |
| Draft (the set-up) | `PUT /draft` (the first save) | `GET /draft` | `PUT /draft` (replaces it) | `DELETE /draft` | New negotiation saves it after every answer; the sidebar shows "Draft: <title>" while it exists. Opening New negotiation asks "Continue your draft or start over?" ("Start over" deletes it); "Discard" in the set-up's header deletes it after asking; creating the negotiation deletes it. |
| Saved labels | `POST /labels` | `GET /labels` | — | `DELETE /labels/{id}` | Saved when you confirm your own kind or unit name in the set-up chat; offered as pills next time. There is no screen that deletes one yet. |

## Rules you might not expect

| Situation | Status | Example |
|---|---|---|
| The id doesn't exist | **404** | `GET /attempts/999` |
| The id in the path isn't a number | **422** | `GET /scenarios/abc` |
| A target that isn't strictly better than the start | **422** | `MORE` with target 100 and start 100; `LESS` with target 110 and start 100 |
| 0 items, more than 6, or two names that differ only in case | **422** | `"Salary"` and `"salary"` |
| A negative number, `NaN` or `Infinity` | **422** | `"start_value": -1` |
| A `PERCENT` start or target above 100 | **422** | `"target_value": 100.5` (100 is accepted) |
| A missing `walk_away_value`, or one outside the range from start to target | **422** | `MORE` from 100 to 200 with `"walk_away_value": 99` |
| `OTHER` without a `kind_label`, or a `kind_label` with another kind | **422** | `"kind": "JOB_TERMS", "kind_label": "Raise"` |
| `CUSTOM` without a `unit_label`, or a `unit_label` with another unit | **422** | `"unit": "COUNT", "unit_label": "sessions"` |
| An avatar over 300 KB, or a file that isn't PNG or JPEG (checked by its first bytes, not its name) | **422** | `loc` is `["body", "file"]` |
| `PATCH /profile` with `"avatar": "upload"` before any image was uploaded | **409** | `"Upload an avatar image first, then choose it"` |
| More than 5 traits, two that differ only in case, a role over 80 characters | **422** | `["Calm", "calm"]` |
| An argument that is empty or longer than 300 characters | **422** | `{"text": "   "}` |
| An unknown field, or a field the client may not set | **422** | `"hidden_limit"`, `"number"` on a round |
| `null` in a PATCH body (leave a field out to keep it unchanged) | **422** | `PATCH /scenarios/1` with `{"title": null}`. The one exception is `meeting_at`, where `null` clears it. |
| `from_round` below 1 or above the parent's number of rounds | **422** | Fork from round 4 of a 3-round attempt |
| An `agreed` field in the close body, with either outcome (even `[]`) | **422** | A `DEAL` takes the counterpart's offer; you don't send values |
| A PATCH of `kind`, `difficulty` or `items`, or a DELETE without `include_attempts=true`, on a scenario that has attempts | **409** | Past attempts keep the parameters they were practised with. Title, context, meeting time, counterpart, role and traits can change at any time. Confirmed deletion in the UI opts in to deleting the practice history. |
| An 11th argument | **409** | `"A negotiation can have at most 10 arguments"` |
| An 11th round | **409** | `max_rounds` is 10; close the attempt or fork from an earlier round |
| A round on a closed attempt, or closing an attempt twice | **409** | |
| A `DEAL` on an attempt with no rounds | **409** | `"There is no offer on the table yet"`. A `NO_DEAL` with no rounds is allowed. |
| A `DEAL` on an offer outside the range from `start_value` to the hidden limit (both included) | **409** | Always `"The counterpart would not agree to these terms."` A defensive guard: the scripted counterpart never makes such an offer, but the backend checks every deal whatever proposed it. |
| `/outcome` while the attempt is `ACTIVE` | **409** | Close it first |
| Deleting an attempt that another attempt was forked from | **409** | Delete the fork first |

- **The body is checked first.** An invalid body is a 422 even when the attempt is already closed or the scenario is locked by attempts.
- **422 errors** have `detail` as a list of `{"loc": [...], "msg": "...", "type": "..."}`, where `loc[-1]` is the field. The input is not echoed back. 404 and 409 errors have `detail` as a plain sentence.
- **The item checks speak plainly, and their `type` names the check.** A whole-item problem has `loc` ending at the item (`["body", "items", 0]` in a scenario, `["body"]` on `/items/check`) and one of these types: `target_not_better` ("Your target should be above what you have now (18,000), since you want more."), `percent_over_100`, `floor_out_of_range` ("Your floor should be between what you have now (18,000) and your target (21,000)."). A label problem has `loc` ending at `unit_label` or `kind_label` and type `unit_label_missing`, `unit_label_not_allowed`, `kind_label_missing` or `kind_label_not_allowed`. Clients should branch on `type`, never on the wording.
- **Round numbers are the server's.** Each new round gets the next number; the client can't choose one.
- **The scripted counterpart** answers every round in the same transaction that saves your message. For each item, round 1 offers your `start_value`, and each round moves an equal step toward the hidden limit until it reaches it exactly at round 4 (`EASY`), 6 (`MEDIUM`) or 8 (`HARD`), then stays there. Offers are rounded to the unit's step (10 for `CURRENCY`, 0.5 for `DAYS`, `HOURS` and `PERCENT`, 1 for `COUNT` and `CUSTOM`) toward your start value, so they never go past the limit and never get worse from one round to the next. Once every offer is final, the reply ends with "This is as far as I can go." The replies never mention a limit.
- **A `DEAL` accepts the latest round's offer.** The agreed values are exactly that round's `counterpart_offer`; the client can't send its own.
- **Forking** creates a new `ACTIVE` attempt on the same scenario, so with the same hidden limits. It copies rounds 1 to `from_round − 1` with both messages and their offers, then adds round `from_round` with your new message and a fresh reply and offer. Its next round is `from_round + 1`. The parent is never changed, and it can be `ACTIVE` or closed.
- **Hidden limits are never returned before close.** No scenario, attempt or round response contains `hidden_limit`; only `/outcome` does, and only after close. If the limit were visible, practising against it would be pointless.
- **Hidden limits keep practice meaningful, but they are not a security boundary against the user.** The client no longer names the agreed values, so retrying a close can't probe a limit. But the scripted counterpart offers the limit itself at a fixed round, so sending enough rounds reveals it, and closing with `NO_DEAL` reveals every limit of the scenario on `/outcome`. Forks share their scenario's limits, so from then on the limits are known for every attempt on that scenario.
- **Changing `items` or `difficulty` redraws the hidden limits.** Changing anything else keeps them. The floor (`walk_away_value`) never affects the limit: the generator doesn't read it.
- **Your floor is yours, not the counterpart's.** `above_floor` on each offer and outcome row means "at least as good as your `walk_away_value`" (a value exactly at the floor counts). It is `null` on outcome rows of a `NO_DEAL`. A floor can be better than what the counterpart will ever offer; then no deal reaches it.
- **Arguments are preparation, not history.** They can be added, changed and deleted even after tries exist; the rounds keep the text you actually sent.
- **The summary is the backend's.** `GET /scenarios/{id}/summary` gives `tries`, `closed_tries`, `argument_count`, `best` (per item, the best agreed value across `DEAL` tries in the item's direction, or `null`), and `steps`: `date_set` (the scenario has a `meeting_at`), `arguments` (at least one), `practised` (a try with at least one round), `closed_above_floor` (a `DEAL` with every item at or above its floor), with `ready_steps` counting the true ones. The frontend only displays it.
- **Older databases get the new columns on startup.** An item saved before floors existed gets its `start_value` as its floor; older scenarios get no meeting time, role or traits, and empty `kind_label` and `unit_label`.
- **Outcome per item:** `REACHED_TARGET` if the agreed value is at least as good as your target, `MAXED_OUT` if it equals the hidden limit, `LEFT_ON_TABLE` otherwise, `NO_DEAL` if there was no deal. `gap_to_limit` is the distance to the limit for `LEFT_ON_TABLE`, 0 for `REACHED_TARGET` and `MAXED_OUT`, and `null` for `NO_DEAL`. `target_was_reachable` says whether the limit was at least as good as your target.
- **Examples (the seeds) behave like a real product's.** The 3 examples are added only on the first start: when the database has no scenarios and has never had its examples (a marker row in `app_meta` records that). An example you delete or rename stays that way after a restart, even if you delete everything. Examples have `is_example: true` (user scenarios `false`); the page shows an "Example" pill and never puts an example in "Next up" while you have your own. Their hidden limits come from `random.Random(42)`, so they are the same on every machine. A database from before R6 keeps the scenarios it has: the upgrade marks the three seed titles as examples once, and adds no examples. Each example has a floor strictly between start and target for every item, and 2 or 3 arguments (one `LEAD`); "Annual salary review" has a meeting time and "Buying a used car" a role and two traits. Arguments come only with their example, so a restart never duplicates them. On a database from before the floors, the existing seeds keep `start_value` as their floor and have no arguments; start from an empty database (`docker compose down -v`, which deletes your data) to get the full examples. Checks that create, edit or delete data run against the e2e stack, never against your own.

## Design decisions

- **The code enforces; nothing else decides.** Hidden limits, the 10-round cap, round numbers, which agreements are possible and every verdict are computed by the backend from stored numbers.
- **The AI will only propose (EX3).** The AI service will write the counterpart's replies. It will have no database access and cannot accept or refuse a deal: the backend checks every agreement against the hidden limits.
- **A scripted counterpart until then, and as the fallback after.** `app/counterpart.py` holds pure functions (no database, no randomness) that pick each round's offers and reply. In EX3 the AI replaces it, and the scripted one stays as the fallback when the AI service is down.
- **History is append-only; forks replace edits.** There is no PATCH or DELETE for a single round. To try a different answer, you fork, so every past attempt stays exactly as it happened.
- **Limits are secret until close.** They are left out of every response schema except the outcome, and the refused-deal error never depends on them.
- **A deal must be one the counterpart offered.** This holds now: a `DEAL` accepts the counterpart's latest offer stored on the server, and the close body has no field for values, so you can't declare a deal the counterpart never offered.
- **Known limitation: hidden limits are simulation values.** They are drawn at random within a range set by the difficulty. They are not a prediction of what your real manager, seller or client would accept.
- **Known limitation: messages do not change the scripted offers.** It concedes on a fixed schedule, so a weak message gets the same offer as a strong one, and you reach the limit just by sending enough rounds. In EX3 the AI replaces it; the scripted one stays as the fallback when the AI service is down.
- **Known limitation: rounds saved before the counterpart existed have no reply or offer.** On a database from before this change, those rounds keep `counterpart_message` `null` and an empty `counterpart_offer`, and a `DEAL` whose latest round has no offer is a 409 (`"There is no offer on the table yet"`). Send one more round, or start a new attempt.

## Project layout

```
.
├── README.md
├── .env.example                # DATABASE_URL and BACKEND_URL, with their defaults
├── compose.yaml                # backend + frontend, volume backend-data, healthchecks
├── compose.e2e.yaml            # override for tests: tmpfs database, ports 8100/8601 (project agora-e2e)
├── CLAUDE.md                   # working rules, backend contract, UI contract
├── proposal.md                 # full project proposal
├── frontend/
│   ├── Dockerfile              # python:3.14-slim, uv 0.13.6, non-root uid 10001, healthcheck; copies static/
│   ├── .dockerignore
│   ├── pyproject.toml          # dependencies, pytest and ruff settings
│   ├── uv.lock                 # exact locked versions
│   ├── .streamlit/config.toml  # theme: palette, bundled fonts, static serving; address = "localhost"
│   ├── static/fonts/           # Source Serif 4 and Inter (woff2) with their OFL license files
│   ├── api.py                  # the only module that uses httpx: one function per call, error sentences, date helpers
│   ├── streamlit_app.py        # the page: Overview, the set-up chat, the room, the practice chat, the outcome
│   ├── tests/
│   │   ├── conftest.py         # fake backend (respx) and AppTest helpers
│   │   ├── test_api.py         # api.py: bodies, timeout, paging, error sentences, arguments, dates
│   │   ├── test_app.py         # the page in-process (AppTest)
│   │   └── test_boundary.py    # streamlit_app.py imports only api, streamlit, string
│   └── e2e/
│       └── test_e2e.py         # one flow in a real browser (Playwright)
└── backend/
    ├── Dockerfile              # python:3.14-slim, uv 0.13.6, non-root uid 10001, healthcheck
    ├── .dockerignore
    ├── pyproject.toml          # dependencies, pytest and ruff settings
    ├── uv.lock                 # exact locked versions
    ├── app/
    │   ├── main.py             # app factory, startup (tables + seed), /health, 422 format
    │   ├── db.py               # DATABASE_URL, engine, foreign keys on, session, adding new columns to older databases
    │   ├── models.py           # enums, tables, request schemas, public schemas
    │   ├── limits.py           # hidden-limit generator and verdicts (pure functions)
    │   ├── counterpart.py      # scripted counterpart: offers and replies (pure functions)
    │   ├── seed.py             # the 3 seed scenarios with floors and arguments
    │   └── routers/
    │       ├── scenarios.py    # scenario CRUD, copy at another level, limit drawing
    │       ├── attempts.py     # attempts, rounds, fork, close, outcome
    │       ├── arguments.py    # arguments: create, list, change, delete
    │       ├── summary.py      # GET /scenarios/{id}/summary
    │       ├── items.py        # POST /items/check
    │       ├── labels.py       # GET /labels
    │       ├── profile.py      # /profile and /profile/images (single user)
    │       └── draft.py        # /draft: the set-up chat's saved state
    └── tests/
        ├── conftest.py         # in-memory app fixture with a seeded Random
        ├── test_models.py      # schemas and table constraints
        ├── test_limits.py      # limit generation and verdicts, MORE and LESS
        ├── test_counterpart.py # offer schedule and reply wording, MORE and LESS
        ├── test_scenarios.py   # scenario API, no-leak checks
        ├── test_attempts.py    # rounds and offers, cap, fork, close, outcome, delete
        ├── test_prep.py        # floors, meeting and counterpart fields, arguments, above_floor, summary, seeds, upgrade
        ├── test_labels.py      # OTHER and kind_label, CUSTOM and unit_label, /labels, /items/check sentences
        ├── test_profile.py     # profile round-trip, pictures (upload, 12 limit, delete), older avatar moved
        ├── test_draft_and_copy.py # the draft (20 KB limit) and copying at another level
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

**Task F0, the scripted counterpart** (backend, on 2026-11-20, uncommitted work on `pivot/negotiation`): the close body changed on purpose (`outcome` only), so the close tests in `test_attempts.py` were rewritten to the new contract. `uv run pytest`: 404 passed. `uv run ruff check .` and `uv run ruff format --check .`: clean. Mutation check: rounding `MORE` offers toward the limit instead of toward the start made 14 tests in `test_counterpart.py` and `test_attempts.py` fail. With the rounding restored, they passed.

**What I re-ran myself** (on 2026-11-20, before committing, from `backend/`): `uv run pytest` (344 passed), `uv run ruff check .` (All checks passed!) and `uv run ruff format --check .` (16 files already formatted).

### EX2: the negotiation frontend and Docker Compose

**Tools:** Claude Code wrote, from my work orders: the scripted counterpart (F0), the preparation backend (R0: floors, the meeting time, the other side, arguments, the summary), the frontend sections of `CLAUDE.md` (F1, R1), `frontend/api.py` and its tests (F2), the page (F3, F4, then the rebuild in R2), the frontend Dockerfile and `compose.yaml` (F5), the browser test and this README (F6, R2). The visual design came from five reference images I gave it (Overview, the room, the set-up chat, the practice chat, the outcome); where an image and the contract in `CLAUDE.md` differed, the contract won.
TODO(Roni): what Claude chat did in EX2 (for example: wrote the work orders, drew or reviewed the reference images, reviewed the UI contract or the page).

**Method:** the same one-work-order-per-step rule. The UI contract (every label, key, message and the API call behind it) was written into `CLAUDE.md` before the page, the tests were written against it, and the page was built to pass them. The backend owns every computed fact (`above_floor`, the best values, the readiness steps), so the page only displays them.

**Where the work stopped or changed course:**
- F2: Streamlit's `AppTest` reruns the whole script, so a button inside a dialog only works if the page keeps the dialog open with a flag in `st.session_state`. Claude Code checked this with a small probe app before writing the tests, and the page follows it.
- F3: Claude Code stopped instead of editing tests: two bugs in its own F2 test helpers (`choose()` stored the label instead of the code a selectbox holds; `texts()` counted each caption twice) made three tests fail. They were fixed in R2, when rewriting the tests was part of the task.
- F4 fault check: with the `try` around sending a message removed, the lost-reply and unsent-text tests failed, as intended; the backend-down test did not, because it fails at the first `GET /health`, before any message is sent.
- R0: adding columns to existing tables needed a small startup upgrade (`create_all` never adds a column), so older databases, including the Compose volume, keep working; an older item gets its start value as its floor.
- R2: the reference images were missing at first, so Claude Code asked before building. It also flagged that a Streamlit button cannot hold two styled lines (the sidebar entry is a button plus a caption under it) and that Source Serif 4's license reserves its name, so that font ships unmodified while Inter is subset to Latin.
- R2 found and fixed: a pill that sends a message could resend itself forever when a rerun came back with the same round count (it now clears itself in a callback); `st.html` drops inline SVG, so the readiness ring is a CSS conic gradient; and Streamlit did not load "Source Serif 4" because the quoted name did not match its font table, so the page uses the CSS family name `SourceSerif4` for the same, unmodified files.
- R2: during a smoke test Claude Code accidentally created two tries on seed scenario 1 in the running Compose stack (port 8000 was not the scratch backend it meant to start). It found exactly those two tries, deleted them, and ran the rest on a separate backend on port 8010.

**My own decisions:**
- TODO(Roni): the decisions that were yours in EX2 (for example: the warm lavender look and the reference images, preparation before practice with a private floor, arguments as quick replies, the tries tree with "You tried instead:", "Revealed: where their line was", no "best try" badge, the scripted counterpart before the AI service).

**How it was checked** (on 2026-11-20, macOS, Docker 29.7.2 with Compose v5.5.1, uncommitted work on `pivot/negotiation`):
- Backend, from `backend/`: `uv run pytest` 477 passed; ruff clean.
- Frontend, from `frontend/`: `uv run pytest` 91 passed; ruff clean; `grep -nE "httpx|sqlmodel|sqlite|st\.connection" streamlit_app.py` prints nothing.
- Compose: `docker compose up --build -d`, both services healthy; the five font files answer 200 from `/app/static/fonts/`, a page load requests them with no 404s, and the browser reports Inter and SourceSerif4 as loaded.
- Browser: `uv run pytest e2e --base-url http://localhost:8501` against the Compose stack: 1 passed (and three passes in a row against a local stack). Since R6 the browser test runs only against the e2e stack (`compose.e2e.yaml`, port 8601), never against the default one.
- Each screen was compared in screenshots with its reference image.

#### What I re-ran myself

I ran the test suites and checked the app in my browser. I asked several LLMs to review the project for edge cases and set up a review agent for an additional pass. When I found an issue, I asked Codex to fix it.

### Codex-assisted EX2 review and fixes

I also used OpenAI Codex to review the course requirements and fix issues I reported with screenshots and feedback. I asked for clearer controls, a simpler editor, and a more obvious way to start and follow a practice chat. Codex updated the profile and sidebar controls, light and dark mode, the editor and its save behavior, and the practice flow, including instructions, argument drafts, suggested replies, and scripted replies. It extended the automated checks for those flows and ran the suites listed in [Latest test results](#latest-test-results).

**Earlier work:** the AI-use notes for the Socratic app, submitted as EX1 and EX2, are in the README at tag [`socratic-final`](https://github.com/EASS-PART-A-2026-X/agora-mind/blob/socratic-final/README.md#ai-use-note).
