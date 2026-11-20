# socratic-mind

Course project (EASS, three services): negotiation training. The repo has the
backend in `backend/` and a frontend folder in `frontend/`. The frontend still
holds the EX2 Streamlit page of the Socratic app (tag `socratic-final`) and is
to be rebuilt in EX2 against the API below. The AI service is EX3 and is out of
scope for now.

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
http://localhost:8501. The frontend commands run the old Socratic page until the
frontend is rebuilt.

## Backend contract

Checked against `backend/app` on 20 Nov 2026. JSON in and out.

| Method | Path | Success | Other answers |
|---|---|---|---|
| GET | `/health` | 200 `{"status":"ok"}` | |
| POST | `/scenarios` | 201, the scenario | 422 |
| GET | `/scenarios?offset=&limit=` | 200, list ordered by id | 422 |
| GET | `/scenarios/{id}` | 200 | 404 |
| PATCH | `/scenarios/{id}` | 200, the scenario | 404, 409 if it has attempts, 422 |
| DELETE | `/scenarios/{id}` | 204, no body | 404, 409 if it has attempts |
| POST | `/scenarios/{id}/attempts` | 201, the attempt, status `ACTIVE` | 404 |
| GET | `/attempts?scenario_id=&offset=&limit=` | 200, list ordered by id | 422 |
| GET | `/attempts/{id}` | 200 | 404 |
| POST | `/attempts/{id}/rounds` | 201, the round | 404, 409, 422 |
| POST | `/attempts/{id}/fork` | 201, the new attempt | 404, 422 |
| POST | `/attempts/{id}/close` | 200, the attempt | 404, 409, 422 |
| GET | `/attempts/{id}/outcome` | 200, list of outcome rows | 404, 409 while `ACTIVE` |
| DELETE | `/attempts/{id}` | 204, no body | 404, 409 if another attempt was forked from it |

`offset` ≥ 0 (default 0), `limit` 1–100 (default 50). A `scenario_id` that
matches nothing gives an empty list. There is no PATCH or DELETE for a round.

**Scenario** as returned: `id`, `title`, `kind`, `counterpart`, `context`,
`difficulty`, `created_at`, `items` (ordered by `position`).

- Create body: `title` (1 to 120 characters after stripping), `kind`
  (`JOB_TERMS`, `PURCHASE`, `FREELANCE`), `counterpart` (1 to 80), `context`
  (0 to 2000, default `""`), `difficulty` (`EASY`, `MEDIUM`, `HARD`, default
  `MEDIUM`), `items` (1 to 6, names unique ignoring case).
- Update body: any subset of those fields. `null` is rejected with 422. `items`
  replaces the whole list. Sending `items` or `difficulty` redraws the hidden
  limits; other fields keep them.

**Item** as returned: `id`, `position` (1..6), `name`, `unit`, `direction`,
`start_value`, `target_value`. Never `hidden_limit`.

- Create body: `name` (1 to 60), `unit` (`CURRENCY`, `DAYS`, `HOURS`,
  `PERCENT`, `COUNT`), `direction` (`MORE` = the user wants a higher value,
  `LESS` = a lower one), `start_value` and `target_value` (finite, ≥ 0; at most
  100 for `PERCENT`).
- The target must be strictly better than the start: higher for `MORE`, lower
  for `LESS`. Otherwise 422.

**Attempt** as returned: `id`, `scenario_id`, `status` (`ACTIVE`, `DEAL`,
`NO_DEAL`), `parent_attempt_id`, `forked_at_round`, `created_at`, `closed_at`,
`rounds` (ordered by number), `rounds_used`, `max_rounds` (always 10).

**Round** as returned: `id`, `attempt_id`, `number` (1..10), `user_message`,
`counterpart_message` (always `null` in EX1), `created_at`.

- Create body: exactly `user_message` (1 to 2000). The server sets `number` to
  the existing rounds + 1.

**Fork** body: `from_round` and `user_message`. `from_round` must be from 1 to
the parent's number of rounds (422 otherwise, `loc == ["body", "from_round"]`).
The new attempt is `ACTIVE`, on the same scenario, with `parent_attempt_id` and
`forked_at_round` set. It copies rounds 1..`from_round`-1 with both messages,
then adds round `from_round` with the new message. The parent may be `ACTIVE`
or closed and is never changed.

**Close** body: `outcome` (`DEAL` or `NO_DEAL`) and `agreed`, a list of
`{item_id, value}` (default empty).

- `NO_DEAL` needs an empty list (422 otherwise). It is allowed with 0 rounds.
- `DEAL` needs exactly one value for every item of the scenario (422 otherwise,
  `loc == ["body", "agreed"]`), at least one round (409), and every value between
  `start_value` and the hidden limit, both included (409 with exactly
  `"The counterpart would not agree to these terms."`, which never depends on
  the limit).
- Order of checks: body (422), then already closed (409), then no rounds (409),
  then the limits (409).

**Outcome row** (only after close): `item_id`, `name`, `unit`, `direction`,
`start_value`, `target_value`, `agreed` (or `null`), `hidden_limit`, `verdict`
(`REACHED_TARGET`, `MAXED_OUT`, `LEFT_ON_TABLE`, `NO_DEAL`), `gap_to_limit`
(distance to the limit for `LEFT_ON_TABLE`, 0 for `REACHED_TARGET` and
`MAXED_OUT`, `null` for `NO_DEAL`), `target_was_reachable`.

`hidden_limit` appears in no response except `/outcome` after close.

**Times**: ISO date-time in UTC, ending with `Z`.

**Shape of errors**

- 422: `detail` is always a list of `{"loc": [...], "msg": "...", "type": "..."}`,
  and nothing else (the input is not echoed). `loc[-1]` is the field name, or
  `"body"` for a whole-body problem such as a `null` in a PATCH.
- A non-integer id in the path (`/attempts/abc`) is a 422 with
  `loc == ["path", "attempt_id"]` (or `"scenario_id"`).
- The body is checked first: an invalid body is a 422 even for a closed
  attempt or a scenario with attempts.
- 404 and 409: `detail` is a plain string, for example:
  - `"Scenario 5 not found"`, `"Attempt 3 not found"`
  - `"Scenario 5 has attempts and can no longer be edited"` (or `deleted`)
  - `"Attempt 3 is DEAL and takes no more rounds"`
  - `"Attempt 3 already has 10 rounds; close it"`
  - `"Attempt 3 is already closed"`
  - `"Attempt 3 has no rounds yet; send at least one before agreeing"`
  - `"The counterpart would not agree to these terms."`
  - `"Attempt 3 is still ACTIVE; close it to see the outcome"`
  - `"Attempt 3 has forks; delete them first"`

**Seed data.** Every backend start adds the 3 seed scenarios (one per kind)
whose titles are missing, with hidden limits from `random.Random(42)`. A seed
that was deleted or renamed therefore comes back on the next start, with the
same limits. Do not use seeds in tests or manual checks that edit or delete.

## Frontend rules (to be rebuilt in EX2 against this API)

The rules below are kept from the Socratic frontend and still apply to the
rebuild. The UI contract (labels, keys, messages) will be written here before
the rebuild starts; the old one is at tag `socratic-final`.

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
- Send exactly the fields the contract above lists. The backend rejects
  unknown fields with 422.
- The backend strips spaces from text, so success messages show the value the
  backend returned, not the value the user typed.
- Widget and form keys are built from the record id, never the loop index.
- User text shown in a label or a message goes through `plain()` (Markdown
  escaping).
- After a successful write: store the message in `st.session_state["notice"]`,
  then call `st.rerun()`.
- Errors are words plus a next step. A traceback in the browser is a bug.
  No automatic retries.
- The rules belong to the backend. The frontend may turn a status or a verdict
  into a label, but it never decides that a round, a fork or a deal is allowed,
  and never computes a verdict or a limit.
- Current Streamlit APIs only: `st.rerun()`, `width="stretch"`. No
  `experimental_*`, no `use_container_width`.

### Design (from the Socratic frontend; revisit when rebuilding)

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