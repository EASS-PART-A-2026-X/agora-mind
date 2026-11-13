# socratic-mind

Course project (EASS, three services). The repo has the backend in
`backend/` and the EX2 Streamlit frontend in `frontend/`. The AI service is
EX3 and is out of scope for now.

## How to work here

- One task per prompt. If a task seems to need files outside the ones the
  prompt lists, stop and ask.
- Do not edit `backend/` unless the prompt says so.
- Never edit a test to make it pass. If a test looks wrong, say so and stop.
- Do not `git commit` or `git push`. I commit after I have checked the work.
- Finish every task with the list of files you changed and the exact commands
  I should run to verify.
- The course lecture pages show a "Recipe Box" app. It is the pattern to
  follow, adapted to this domain. Where a lecture page and this file disagree,
  this file wins.
  - Lecture 4 (frontend): https://eass-part-a-2026-x.github.io/lecture-notes/lectures/04-browser-frontend.html
  - Lecture 5 (states and tests): https://eass-part-a-2026-x.github.io/lecture-notes/lectures/05-frontend-reliability-testing.html

## Commands

| What | Folder | Command |
|---|---|---|
| Backend | `backend/` | `uv run uvicorn app.main:app --reload` |
| Backend tests | `backend/` | `uv run pytest` |
| Frontend | `frontend/` | `uv run streamlit run streamlit_app.py` |
| Frontend tests | `frontend/` | `uv run pytest` |
| Browser test | `frontend/` | `uv run pytest e2e --base-url http://localhost:8501` |
| Lint | each service | `uv run ruff check . && uv run ruff format --check .` |

The backend listens on http://localhost:8000 (docs at `/docs`), the frontend on
http://localhost:8501.

## Frontend rules

- The frontend is its own uv project in `frontend/` (Python 3.14, like the
  backend image). Entry file: `streamlit_app.py`. Ruff settings are the same
  as in `backend/pyproject.toml`.
- It reaches data only through the backend's HTTP API. It never opens the
  database: no `sqlite3`, `sqlmodel` or `st.connection`.
- `frontend/api.py` is the only file that imports `httpx` or builds URLs.
  `streamlit_app.py` imports only `streamlit`, `api` and `string`.
- Use `httpx` in the frontend, not `httpx2` and not `requests` (the test mock
  library respx only intercepts `httpx`). Every call uses the explicit timeout
  `httpx.Timeout(10.0, connect=2.0)`.
- The backend address is the environment variable `BACKEND_URL`, default
  `http://localhost:8000`.
- Send exactly the fields the contract below lists. The backend rejects
  unknown fields with 422. The list endpoints take no query parameters, so do
  not send `limit`.
- The backend strips spaces from text, so success messages show the value the
  backend returned, not the value the user typed.
- Widget and form keys are built from the record id, never the loop index.
- User text shown in a label or a message goes through `plain()` (Markdown
  escaping).
- After a successful write: store the message in `st.session_state["notice"]`,
  then call `st.rerun()`.
- Errors are words plus a next step. A traceback in the browser is a bug.
  No automatic retries.
- The state machine belongs to the backend. The frontend may turn a state into
  a label and may work out the one next state to ask for, but it never decides
  that a step is allowed or refused.
- Current Streamlit APIs only: `st.rerun()`, `width="stretch"`. No
  `experimental_*`, no `use_container_width`.

## Backend contract

Checked against `backend/app` on 13 Nov 2026. JSON in and out.

| Method | Path | Success | Other answers |
|---|---|---|---|
| GET | `/health` | 200 `{"status":"ok"}` | |
| POST | `/dilemmas` | 201, the dilemma | 422 |
| GET | `/dilemmas` | 200, list ordered by id | |
| GET | `/dilemmas/{id}` | 200 | 404 |
| PATCH | `/dilemmas/{id}` | 200, the dilemma | 404, 422 |
| DELETE | `/dilemmas/{id}` | 204, no body | 404, 409 if it has sessions |
| POST | `/sessions` | 201, the session, state `TURN_1` | 422 |
| GET | `/sessions` | 200, list ordered by id | |
| GET | `/sessions/{id}` | 200 | 404 |
| PATCH | `/sessions/{id}` | 200, the session | 404, 409, 422 |
| DELETE | `/sessions/{id}` | 204, no body (allowed in every state) | 404 |

**Dilemma** as returned: `id` (int), `title`, `prompt`, `category`.

- Create body: exactly `title` (1 to 120 characters after stripping), `prompt`
  (not empty), `category` (1 to 50 characters).
- Update body: any subset of those three. `null` is rejected with 422.

**Session** as returned: `id` (int), `dilemma_id` (int), `thesis`, `state`,
`created_at` (ISO date-time, UTC, ends with `Z`).

- Create body: exactly `dilemma_id` (positive int) and `thesis` (not empty).
  Sending `state` is a 422. A `dilemma_id` that does not exist is a 422.
- Update body: `thesis` and/or `state`, nothing else. `dilemma_id`, `id` and
  `created_at` are a 422.
- States: `TURN_1` -> `TURN_2` -> `TURN_3` -> `COMPLETED`. The only accepted
  `state` is the one next step. The same state, a skipped step or a step back
  is a 409. Any PATCH to a `COMPLETED` session is a 409, even a thesis-only one.

**Shape of errors**

- 422: `detail` is always a list of `{"loc": [...], "msg": "...", "type": "..."}`.
  `loc[-1]` is the field name, or `"body"` for a whole-body problem such as a
  `null` in a PATCH. The unknown-dilemma 422 has the same shape, with
  `loc == ["body", "dilemma_id"]`.
- 404 and 409: `detail` is a plain string, for example
  `"Dilemma 5 has sessions; delete them first"`,
  `"Session 3 is COMPLETED and can no longer change"`,
  `"Cannot move session 3 from TURN_1 to TURN_3; the only allowed next state is TURN_2"`.
- FastAPI's own 422 items also carry `input` and sometimes `ctx`; read only `loc` and `msg`.
- A non-integer id in the path (`/sessions/abc`) is a 422 with `loc == ["path", "session_id"]`.
- The body is checked first: an invalid PATCH body is a 422 even for a missing id or a `COMPLETED` session.

**Seed data.** Every backend start adds the 4 seed dilemmas whose titles are
missing. A seed that was deleted or renamed therefore comes back on the next
start. Do not use seeds in tests or manual checks that edit or delete.

## UI contract

Tests and the browser test are written against these names. Change a name
here first, then in the code.

Page title and heading: `socratic-mind`.

Tabs, in this order: `Dilemmas`, `Add a dilemma`, `Sessions`, `Start a session`.

| Where | Element | Label | Key |
|---|---|---|---|
| Add a dilemma | form | | `add-dilemma` (uses `clear_on_submit=True`) |
| | text input | `Title` (max 120, `required=True`) | `add-dilemma-title` |
| | text area | `Prompt` | `add-dilemma-prompt` |
| | text input | `Category` (max 50) | `add-dilemma-category` |
| | submit | `Add dilemma` | `add-dilemma-submit` |
| Dilemmas | expander per dilemma | `{title} · {category}` | |
| | form | | `dilemma-{id}` |
| | inputs | `Title`, `Prompt`, `Category` | `dilemma-{id}-title`, `-prompt`, `-category` |
| | submit | `Save dilemma` | `dilemma-{id}-save` |
| | submit | `Delete dilemma` | `dilemma-{id}-delete` |
| Start a session | form | | `start-session` (no `clear_on_submit`) |
| | select box | `Dilemma` (options show dilemma titles) | `start-{version}-dilemma` |
| | text area | `Your thesis` | `start-{version}-thesis` |
| | submit | `Start session` | `start-session-submit` |
| Sessions | expander per session | `Session {id} · {dilemma title} · {progress}` | |
| | form | | `session-{id}` |
| | text area | `Thesis` | `session-{id}-thesis` |
| | submit | `Save thesis` | `session-{id}-save` |
| | submit | `Next turn` | `session-{id}-next` |
| | submit | `Delete session` | `session-{id}-delete` |

`{version}` is a counter in `st.session_state` that goes up only after a
session was created, so a rejected submit keeps the typed thesis.

`{progress}` is `Turn 1 of 3`, `Turn 2 of 3`, `Turn 3 of 3` or `Completed`.

A `COMPLETED` session shows its thesis as text and offers only `Delete session`.

**Success messages**

- `Added {title}.` / `Saved {title}.` / `Deleted {title}.`
- `Started session {id}.`
- `Saved the thesis of session {id}.`
- `Session {id}: {progress}.` (after "Next turn")
- `Deleted session {id}.`

**Frontend checks** (shown with `st.warning`, nothing is sent)

- `Give the dilemma a title before saving.`
- `Write your thesis before starting.`

### Error states (do not build these until a prompt asks for them)

A `Refresh` button (key `refresh`) sits under the heading. It only reruns the
script, in the same browser session.

Empty states (`st.info`):

- `No dilemmas yet. Add one in the 'Add a dilemma' tab.`
- `No sessions yet. Start one in the 'Start a session' tab.`
- In "Start a session" when there are no dilemmas: `Add a dilemma first.`

Error messages (`api.py` raises them, the page shows `str(error)`):

| Case | Sentence |
|---|---|
| Request not sent (refused, DNS, connect timeout, bad URL) | `Cannot reach the backend at {BACKEND_URL}. Start it (uv run uvicorn app.main:app --reload in backend/) and press Refresh.` |
| No reply to a GET | `The backend took too long to answer. Press Refresh to try again.` |
| No reply to POST, PATCH or DELETE | `The backend did not answer in time. Your change may have been saved. Press Refresh and check before trying again.` |
| 422 | `Please fix: {field}: {msg}` (several joined with `; `) |
| 404 | `That item no longer exists. Press Refresh.` |
| 409 on deleting a dilemma | `This dilemma still has sessions. Delete them in the Sessions tab first.` |
| 409 on updating a session | `This session has already moved on or is completed. Press Refresh to see where it stands.` |
| Any other error status | `The backend failed ({code}). Check its logs.` |
| 2xx reply that is not JSON | `The service at {BACKEND_URL} did not answer like the socratic-mind API. Check BACKEND_URL.` |


## Design

Mood: the agora at dusk. A dark night sky over the Acropolis; the content
sits on a translucent dark panel with a Greek key border along its top.
Athena's owl as an emblem above the h1, olive-branch dividers between main
sections. Calm, generous spacing, few elements. It should feel like a
dialogue, not a dashboard.

Palette
- Background (night) #141E38, secondary background (aegean) #24345C
- Text (marble) #ECE6DA, muted text #A9B1C6
- Primary (lamp gold, the one accent) #E0B45C
- Completed and ornaments (olive) #8A9A5B
Any text must keep a contrast of at least 4.5:1 with its background.
Measured: marble on night 13.3, on aegean 9.8; gold on night 8.5, on aegean
6.3; muted on night 7.7, on aegean 5.7; olive on night 5.4, but on aegean
only 4.0, so olive is never text on the aegean background.
Meaning is never carried by color alone.

Type: GFS Didot for headings, Alegreya for body text, each with a serif
fallback stack.

Voice: short, second person, curious. Tagline under the heading:
"Examine a claim. Defend it through three questions."
Quote, small: "The unexamined life is not worth living." (Socrates, in
Plato's Apology)

Design rules
- Labels, keys, tab names and messages in the UI contract do not change
  unless a prompt says so. Tests depend on them.
- The h1 text stays "socratic-mind".
- Theme first: colors and fonts go in .streamlit/config.toml. CSS only for
  what the theme cannot do.
- CSS is one static string in streamlit_app.py. Selectors use data-testid
  attributes or our own classes, never generated st-emotion-cache-* names.
- Never put user or backend text inside HTML. User text is shown only
  through normal Streamlit elements, after plain().
- No external images. Ornaments (for example a Greek key border) are CSS or
  inline SVG.