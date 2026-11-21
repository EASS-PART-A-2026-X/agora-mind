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
- Test data never reaches real data. Anything that creates, edits or deletes
  records to verify a change (the browser test, screenshots, manual checks)
  runs against the e2e stack: `docker compose -p socratic-e2e -f compose.yaml
  -f compose.e2e.yaml up --build -d --wait` (backend 8100, frontend 8601, a
  `tmpfs` database), and ends with `docker compose -p socratic-e2e down -v`.
  Nothing writes to the default project's `backend-data` volume. A run still
  deletes what it created. The only exception is a cleanup the prompt asks
  for, which prints what it deleted and asks first about anything that isn't
  clearly a test record.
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
| E2E stack up | repo root | `docker compose -p socratic-e2e -f compose.yaml -f compose.e2e.yaml up --build -d --wait` |
| Browser test | `frontend/` | `uv run pytest e2e --base-url http://localhost:8601` (refuses any other port) |
| E2E stack down | repo root | `docker compose -p socratic-e2e down -v` |
| Lint | each service | `uv run ruff check . && uv run ruff format --check .` |

The backend listens on http://localhost:8000 (docs at `/docs`), the frontend on
http://localhost:8501. The frontend commands run the old Socratic page until the
frontend is rebuilt.

## Backend contract

Checked against `backend/app` on 21 Nov 2026 (after task R6). JSON in and out,
except the avatar upload (multipart) and the avatar image.

| Method | Path | Success | Other answers |
|---|---|---|---|
| GET | `/health` | 200 `{"status":"ok"}` | |
| POST | `/scenarios` | 201, the scenario | 422 |
| GET | `/scenarios?offset=&limit=` | 200, list ordered by id | 422 |
| GET | `/scenarios/{id}` | 200 | 404 |
| PATCH | `/scenarios/{id}` | 200, the scenario | 404, 409 for `kind`/`difficulty`/`items` if it has attempts, 422 |
| DELETE | `/scenarios/{id}` | 204, no body (its arguments go too) | 404, 409 if it has attempts |
| GET | `/scenarios/{id}/summary` | 200, the summary | 404 |
| POST | `/scenarios/{id}/arguments` | 201, the argument | 404, 409 at the 11th, 422 |
| GET | `/scenarios/{id}/arguments` | 200, list: `LEAD` first, then by `position` | 404 |
| PATCH | `/arguments/{id}` | 200, the argument | 404, 422 |
| DELETE | `/arguments/{id}` | 204, no body | 404 |
| POST | `/scenarios/{id}/attempts` | 201, the attempt, status `ACTIVE` | 404 |
| GET | `/attempts?scenario_id=&offset=&limit=` | 200, list ordered by id | 422 |
| GET | `/attempts/{id}` | 200 | 404 |
| POST | `/attempts/{id}/rounds` | 201, the round with the counterpart's reply and offer | 404, 409, 422 |
| POST | `/attempts/{id}/fork` | 201, the new attempt | 404, 422 |
| POST | `/attempts/{id}/close` | 200, the attempt | 404, 409, 422 |
| GET | `/attempts/{id}/outcome` | 200, list of outcome rows | 404, 409 while `ACTIVE` |
| DELETE | `/attempts/{id}` | 204, no body | 404, 409 if another attempt was forked from it |
| POST | `/items/check` | 200 `{"ok": true}` | 422 |
| GET | `/labels` | 200 `{"kind_labels": [...], "unit_labels": [...]}` | |
| GET | `/profile` | 200, the profile | |
| PATCH | `/profile` | 200, the profile | 409 for `avatar: "upload"` without an image, 422 |
| PUT | `/profile/avatar` | 200, the profile (`avatar` becomes `"upload"`) | 422 |
| GET | `/profile/avatar` | 200, the image (`image/png` or `image/jpeg`) | 404 if none |

`offset` ≥ 0 (default 0), `limit` 1–100 (default 50). A `scenario_id` that
matches nothing gives an empty list. There is no PATCH or DELETE for a round.

**Scenario** as returned: `id`, `title`, `kind`, `kind_label`, `counterpart`, `context`,
`difficulty`, `created_at`, `meeting_at` (or `null`), `counterpart_role`,
`counterpart_traits`, `is_example` (true only for the examples added on first
start; never in a create or update body, where it is a 422), `items` (ordered
by `position`).

- Create body: `title` (1 to 120 characters after stripping), `kind`
  (`JOB_TERMS`, `PURCHASE`, `FREELANCE`, `OTHER`), `kind_label` (1 to 30 after
  stripping, required when `kind` is `OTHER`; must be empty, the default `""`,
  for any other kind), `counterpart` (1 to 80), `context`
  (0 to 2000, default `""`), `difficulty` (`EASY`, `MEDIUM`, `HARD`, default
  `MEDIUM`), `items` (1 to 6, names unique ignoring case), `meeting_at`
  (ISO date-time, optional, default `null`; no zone = UTC, any zone is
  converted; returned in UTC with `Z`), `counterpart_role` (0 to 80, default
  `""`), `counterpart_traits` (0 to 5 strings, each 1 to 30 after stripping,
  unique ignoring case, default `[]`).
- Update body: any subset of those fields. `null` is rejected with 422, except
  `meeting_at: null`, which clears it. `kind_label` is checked against the kind
  the scenario will have after the update (422 at `["body", "kind_label"]`,
  before any 409); changing `kind` away from `OTHER` without sending
  `kind_label` clears it. `kind_label` is not locked by attempts. `items` replaces the whole list. Sending
  `items` or `difficulty` redraws the hidden limits; other fields keep them.
- Once the scenario has attempts, an update that contains `kind`,
  `difficulty` or `items` is a 409 (the whole update; nothing is applied).
  `title`, `context`, `meeting_at`, `counterpart`, `counterpart_role` and
  `counterpart_traits` may change at any time.

**Item** as returned: `id`, `position` (1..6), `name`, `unit`, `unit_label`, `direction`,
`start_value`, `target_value`, `walk_away_value`. Never `hidden_limit`.

- Create body: `name` (1 to 60), `unit` (`CURRENCY`, `DAYS`, `HOURS`,
  `PERCENT`, `COUNT`, `CUSTOM`), `unit_label` (1 to 20 after stripping,
  required for `CUSTOM`, must be empty, the default `""`, otherwise; 422 at
  `[..., "unit_label"]`), `direction` (`MORE` = the user wants a higher value,
  `LESS` = a lower one), `start_value` and `target_value` (finite, ≥ 0; at most
  100 for `PERCENT`).
- The target must be strictly better than the start: higher for `MORE`, lower
  for `LESS`. Otherwise 422.
- `walk_away_value` (the user's floor) is required and must lie between
  `start_value` and `target_value`, both included (422 otherwise, with `loc`
  ending at the item: `["body", "items", i]`). It never affects the hidden
  limit. Items saved before floors existed get `start_value` as their floor.
- The item checks are plain sentences, and each has a `type` naming it (branch
  on the `type`, never on the wording). `loc` ends at the item for these:
  `target_not_better` ("Your target should be above what you have now
  (18,000), since you want more." / "… below what you have now (30 days),
  since you want less."), `percent_over_100` ("A percentage can't be more
  than 100%, so keep what you have now and your target at 100 or below."),
  `floor_out_of_range` ("Your floor should be between what you have now
  (18,000) and your target (21,000)."). Values are formatted like the UI's
  numbers (a `CUSTOM` value with its label: "2 sessions"). The label checks
  have types `unit_label_missing`, `unit_label_not_allowed`,
  `kind_label_missing`, `kind_label_not_allowed`.
- `POST /items/check` takes exactly one item create body and answers 200
  `{"ok": true}` or the same 422s as `POST /scenarios`, with `loc` relative to
  the item (`["body"]` for a whole-item problem, `["body", "<field>"]`
  otherwise). It stores nothing.
- "At or above the floor" (`above_floor`) means at least as good as
  `walk_away_value` in the item's direction; a value exactly at the floor
  counts.

**Argument** as returned: `id`, `scenario_id`, `text`, `priority` (`LEAD`,
`BACKUP`), `position` (1, 2, … in the order added), `created_at`.

- Create body: `text` (1 to 300 after stripping), `priority` (default
  `BACKUP`). At most 10 per scenario: the 11th is a 409 with exactly
  `"A negotiation can have at most 10 arguments"`.
- Update body: `text` and/or `priority`; `null` is a 422; `{}` changes nothing.
- Arguments may be added, changed and deleted even when the scenario has
  attempts (rounds keep the text that was sent). Deleting the scenario
  deletes them.

**Summary** (`GET /scenarios/{id}/summary`), computed by the backend:
`tries`, `closed_tries`, `argument_count`, `best` (one entry per item in
position order: `{item_id, value, above_floor}`, the best agreed value across
`DEAL` attempts in the item's direction, or `value` and `above_floor` both
`null` if there is none), `steps`, in this order (`date_set`: `meeting_at` is not null; `arguments`:
`argument_count >= 1`; `practised`: an attempt with at least one round;
`closed_above_floor`: a `DEAL` attempt where every item is above the floor),
`ready_steps` (how many of the 4 steps are true). The frontend displays it and
never recomputes it.

**Attempt** as returned: `id`, `scenario_id`, `status` (`ACTIVE`, `DEAL`,
`NO_DEAL`), `parent_attempt_id`, `forked_at_round`, `created_at`, `closed_at`,
`rounds` (ordered by number), `rounds_used`, `max_rounds` (always 10).

**Round** as returned: `id`, `attempt_id`, `number` (1..10), `user_message`,
`counterpart_message`, `counterpart_offer` (a list of
`{item_id, value, above_floor}`, one per item, ordered by item `position`),
`created_at`.

- Create body: exactly `user_message` (1 to 2000). The server sets `number` to
  the existing rounds + 1, and in the same transaction stores the counterpart's
  reply and its offer for every item.
- Until EX3 the reply comes from the scripted counterpart
  (`backend/app/counterpart.py`), which ignores the message text. For each
  item, round 1 offers `start_value`; each round moves an equal step toward the
  hidden limit and reaches it exactly at round 4 (`EASY`), 6 (`MEDIUM`) or 8
  (`HARD`), then stays there. Offers are on the unit's step grid (10 for
  `CURRENCY`, 0.5 for `DAYS`, `HOURS`, `PERCENT`, 1 for `COUNT` and `CUSTOM`), rounded
  toward the start, never past the limit, never worse than the round before.
  When every offer is final the reply ends with "This is as far as I can go."
  Replies are 1–2 English sentences and never say "limit", "hidden", "maximum"
  or "ceiling".
- Rounds saved before offers existed (an older database) have
  `counterpart_message` `null` and an empty `counterpart_offer`.

**Fork** body: `from_round` and `user_message`. `from_round` must be from 1 to
the parent's number of rounds (422 otherwise, `loc == ["body", "from_round"]`).
The new attempt is `ACTIVE`, on the same scenario, with `parent_attempt_id` and
`forked_at_round` set. It copies rounds 1..`from_round`-1 with both messages and
their offers, then adds round `from_round` with the new message and a fresh
scripted reply and offer. The parent may be `ACTIVE` or closed and is never
changed.

**Close** body: exactly `outcome` (`DEAL` or `NO_DEAL`). Any other field,
including `agreed` (even `[]`), is a 422 (`loc == ["body", "agreed"]`).

- `NO_DEAL` stores no values. It is allowed with 0 rounds.
- `DEAL` accepts the latest round's `counterpart_offer`: those values become the
  agreed values. With no rounds (or a latest round without offers) it is a 409
  with exactly `"There is no offer on the table yet"`.
- Defensive guard: every accepted value must lie between `start_value` and the
  hidden limit, both included (409 with exactly
  `"The counterpart would not agree to these terms."`, which never depends on
  the limit). The scripted counterpart never triggers it.
- Order of checks: body (422), then already closed (409), then no offer (409),
  then the limits (409).

**Outcome row** (only after close): `item_id`, `name`, `unit`, `unit_label`, `direction`,
`start_value`, `target_value`, `walk_away_value`, `agreed` (or `null`),
`above_floor` (or `null` for `NO_DEAL`), `hidden_limit`, `verdict`
(`REACHED_TARGET`, `MAXED_OUT`, `LEFT_ON_TABLE`, `NO_DEAL`), `gap_to_limit`
(distance to the limit for `LEFT_ON_TABLE`, 0 for `REACHED_TARGET` and
`MAXED_OUT`, `null` for `NO_DEAL`), `target_was_reachable`.

`hidden_limit` appears in no response except `/outcome` after close.

**Labels** (`GET /labels`): `kind_labels` and `unit_labels`, the non-empty
labels already stored, distinct ignoring case (the earliest spelling wins),
sorted ignoring case. For suggestions only.

**Profile** (one user, row id 1, created on first read): returned as
`display_name` (1 to 40 after stripping, default `"You"`), `avatar` (one of
`preset-1` … `preset-8`, default `preset-1`, or `"upload"`),
`has_avatar_image`, `updated_at`.

- `PATCH /profile`: `display_name` and/or `avatar`; `null` is a 422; `{}`
  changes nothing. `avatar: "upload"` with no stored image is a 409 with exactly
  `"Upload an avatar image first, then choose it"`. Choosing a preset keeps the
  stored image.
- `PUT /profile/avatar`: multipart, field `file`. PNG or JPEG, recognised by
  its first bytes (not the file name or content type), at most 300 KB (307,200
  bytes), stored as sent. It sets `avatar` to `"upload"`. Errors are 422 at
  `["body", "file"]`: type `avatar_too_large` ("That image is larger than 300
  KB. Pick a smaller one."), type `avatar_not_an_image` ("That file isn't a PNG
  or JPEG image. Pick a .png or .jpg file."), or FastAPI's missing-field error.
- `GET /profile/avatar`: the stored bytes with `image/png` or `image/jpeg`, or
  404 `"There is no avatar image yet"`.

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
  - `"There is no offer on the table yet"`
  - `"The counterpart would not agree to these terms."`
  - `"Attempt 3 is still ACTIVE; close it to see the outcome"`
  - `"Attempt 3 has forks; delete them first"`
  - `"Argument 3 not found"`
  - `"There is no avatar image yet"`, `"Upload an avatar image first, then choose it"`
  - `"A negotiation can have at most 10 arguments"`

**Seed data (the examples).** The 3 examples (one per built-in kind) are added
only on the first start: when the database has no scenarios and no
`app_meta` row `examples_added`. That row is written on every first start,
also when an existing database already has scenarios (then no examples are
added). So an example that was deleted or renamed stays that way, even if
every scenario is deleted. Examples have `is_example: true`; user scenarios
`false`. Hidden limits come from `random.Random(42)`, one derived Random per
example. The upgrade that adds `is_example` marks rows with the three seed
titles once. Each example has a floor strictly between start and target for every item, and 2 or 3 arguments (one
`LEAD`); "Annual salary review" has a `meeting_at`, "Buying a used car" a
`counterpart_role` and two `counterpart_traits`. An example's arguments are
added only together with it, so a restart never duplicates them.

## Frontend rules

The frontend is the negotiation UI: Overview, a set-up chat, the room, the
practice chat and the outcome, against the backend contract above. The UI
contract below is the target for the rebuild.

- The frontend is its own uv project in `frontend/` (Python 3.14, like the
  backend image). Entry file: `streamlit_app.py`. Ruff settings are the same
  as in `backend/pyproject.toml`.
- It reaches data only through the backend's HTTP API. It never opens the
  database: no `sqlite3`, `sqlmodel` or `st.connection`.
- `frontend/api.py` is the only file that imports `httpx` or builds URLs.
  `streamlit_app.py` imports only `streamlit`, `api` and `string`. So the few
  date and time helpers the page needs (the viewer's "now", days until a
  meeting, turning a picked local date and time into UTC) also live in
  `api.py`, next to the calls.
- Use `httpx`, not `httpx2` and not `requests` (respx only intercepts
  `httpx`). Every call uses the explicit timeout `httpx.Timeout(10.0,
  connect=2.0)`.
- The backend address is the environment variable `BACKEND_URL`, default
  `http://localhost:8000`.
- Send exactly the fields the backend contract lists. The backend rejects
  unknown fields with 422.
- The backend strips spaces from text, so success messages show the value the
  backend returned, not the value the user typed.
- Widget, form and container keys are built from the record id, never the loop
  index. Screens that have no record yet (the set-up chat) use fixed keys plus
  the step number.
- User text and backend text shown in a label, a button, a pill, a badge or a
  message go through `plain()` (Markdown escaping).
- After a successful write: store the message in `st.session_state["notice"]`,
  then call `st.rerun()`. The next run shows the notice once and removes it.
  Sending a chat message is the one exception: the new round on screen is the
  confirmation.
- Errors are words plus a next step. A traceback in the browser is a bug.
  No automatic retries.
- The rules and every computed fact belong to the backend. The frontend may
  turn a status, an offer, a verdict or a step into words, and may draw numbers
  it was given (positions on a bar, the difference between two offers it
  received), but it never decides that a round, a fork or a deal is allowed,
  never ranks tries, and never computes a verdict, a limit, a "best", a floor
  check or a readiness step. `best`, `steps`, `ready_steps` and `above_floor`
  come from the backend as they are.
- Where the UI disables something the backend would refuse (the locked fields
  in Edit), the backend's 409 is still handled and shown in words.
- Current Streamlit APIs only: `st.rerun()`, `width="stretch"`, `st.dialog`,
  `st.pills`, `st.popover`, `st.badge`, `st.query_params`, `st.context`. No
  `experimental_*`, no `use_container_width`.

### Design: warm and inviting, calm, editorial

Palette

| Name | Hex | Used for |
|---|---|---|
| cream | `#F7F3EE` | page background |
| surface | `#FFFDFB` | cards, sidebar |
| lavender | `#EDE8F5` | the steps panel, "Backup" pills, your chat bubbles |
| lavender row | `#F4F0FA` | alternate rows, the open sidebar entry |
| peach | `#F6E3D6` | the counterpart's monogram, the "Edit" pill |
| line | `#E6DFEE` | 1px borders (not text) |
| ink | `#2A2540` | text |
| muted | `#655F73` | secondary text, captions |
| purple | `#5B4A9A` | the only accent: primary buttons, links, the current-offer dot; white text on it |
| green | `#3D7556` | at or above the floor, done steps; never text on peach |
| rust | `#A04E2A` | below the floor, warnings |

Text contrast (WCAG ratio, measured):

| Text | cream | surface | lavender | lavender row | peach |
|---|---|---|---|---|---|
| ink | 13.2 | 14.4 | 12.2 | 13.0 | 11.7 |
| muted | 5.5 | 6.0 | 5.1 | 5.4 | 4.9 |
| purple | 6.6 | 7.2 | 6.0 | 6.5 | 5.8 |
| green | 4.9 | 5.3 | 4.50 | 4.8 | 4.35, not allowed |
| rust | 5.3 | 5.7 | 4.8 | 5.2 | 4.7 |

White on purple: 7.3. Green on lavender passes with no margin (4.504), so
green words on lavender stay at normal weight or larger and never shrink below
the body size. Meaning is never carried by color alone: every state also has
words (and an icon where it helps).

Type: Source Serif 4 for headings and big numbers; Inter for everything else.
Both are bundled in `frontend/static/fonts/` (woff2 files plus their OFL
license files), served with `[server] enableStaticServing = true` and declared
under `[[theme.fontFaces]]` in `.streamlit/config.toml` (URLs
`app/static/fonts/<file>.woff2`), so they work offline and in Docker. The
Dockerfile copies `static/`.

Shapes: cards with an 18px radius and a 1px line; pill buttons (999px radius);
no shadows except on the chat input; no gradients except the soft bar under
"Your numbers"; no emoji. Icons are Streamlit material icons
(`:material/name:`).

Design rules

- Labels, keys and messages in the UI contract do not change unless a prompt
  says so. Tests depend on them.
- Theme first: colors and fonts go in `.streamlit/config.toml`. CSS only for
  what the theme cannot do.
- CSS is one static string in `streamlit_app.py`. Selectors use `data-testid`
  attributes or `st-key-*` classes (from `key=` on containers and widgets),
  never generated `st-emotion-cache-*` names.
- Never put user or backend text inside HTML. The bars and the ring are HTML
  built only from numbers and fixed words, each with an `aria-label` that states
  the numbers; item names, titles and messages are shown outside them with
  normal Streamlit elements, after `plain()`. A monogram is a keyed container
  holding `plain()` of the counterpart's first character, styled by CSS.
- The one exception is a chat avatar with initials (the counterpart's, or the
  user's default): a small SVG built by `api.py` from at most two letters,
  XML-escaped, on a fixed color. It is an image passed to
  `st.chat_message(avatar=...)`, never HTML in the page.
- No external images. Bundled images live in `frontend/static/avatars/`.
- Bars are display-only and must not look like sliders: a thin rail, thin
  vertical ticks with their labels (now, your floor dashed, target, their line
  in green, earlier offers as short muted ticks, a fork's parent as a muted
  tick), and at most one dot: the current offer (practice), the agreed value
  (outcome) or the best value (Overview), 10px, purple, with no ring, shadow
  or border. No dots or round handles at the ends. Bar parts carry the classes
  `bar-rail`, `bar-fill`, `bar-room`, `bar-tick` and `bar-dot` only.
- Bar labels: marks with the same value share one label ("Now and your floor
  1,200", "Floor and their line 2", "Target and their line 3"); labels closer
  than 22% of the bar go on another line, so no two labels overlap.
- The chat input's container has the main column's max width and padding, so
  its edges line up with the cards above.
- Numbers have thousands separators and no currency symbol, with the unit in
  words: `CURRENCY` "18,000", `DAYS` "12 days" (1: "1 day"), `HOURS` "4.5 hours"
  (1: "1 hour"), `PERCENT` "7.5%", `COUNT` "3". A whole number has no
  decimals; otherwise up to 2, trailing zeros removed.
- Dates are shown in the viewer's time zone (`st.context.timezone`, UTC if
  unknown): "Wed 3 Dec, 09:00"; today's date as "Thursday, 20 November".

### UI contract

Words in quotes are exact. `<…>` is filled in at run time; user and backend text
in it goes through `plain()`. "Notice" means the post-write notice above. N is a
try's number: the scenario's attempts ordered by `id`, numbered 1, 2, 3…
(deleting a try renumbers later ones). R is "the round you're on":
`rounds_used + 1`, at most 10.

**Navigation and loading**

The open screen lives in `st.query_params`, so a reload keeps it:

| Params | Screen |
|---|---|
| none | Overview |
| `new=1` | New negotiation (the set-up chat) |
| `scenario=<id>` | The room |
| `scenario=<id>&view=tries` | All tries of a scenario (the tries tree) |
| `attempt=<id>` | Practice chat while `ACTIVE`; Outcome once closed |
| `attempt=<id>&view=chat` | A closed try's conversation, read-only |

Spinner texts: "Loading your negotiations…" (sidebar, Overview, the set-up's
labels), "Loading the room…" (room, tries), "Loading the conversation…"
(practice chat), "Loading the outcome…" (outcome), "Checking…" (`POST
/items/check`), "Saving…" (writes), "Sending…" (a message).
Lists are read page by page (`limit=100`) until a page comes back short.

Labels: kind `JOB_TERMS` "Job terms", `PURCHASE` "Purchase", `FREELANCE`
"Freelance", `OTHER` its `kind_label`; difficulty "Easy", "Medium", "Hard";
unit "Money", "Days", "Hours", "Percent", "Count", `CUSTOM` its `unit_label`
(numbers: "3 sessions"); direction "More", "Less"; priority `LEAD` "Lead
with this", `BACKUP` "Backup".

Steps (from the backend's `summary.steps`, in this order), each with a
one-line why under it as a caption:

| Step | Words | Why |
|---|---|---|
| `date_set` | "Set a date for the real talk" | "A date turns practice into a plan." |
| `arguments` | "Write your arguments" | "Two or three points you want them to hear." |
| `practised` | "Practise once" | "Say it out loud once before it counts." |
| `closed_above_floor` | "Close a deal above your floor" | "Proof you can get what you need." |

The words are the same whether the step is done or not. A done step has
`:material/check_circle:` in green, its words and a green badge "Done"; a
not-done step has `:material/radio_button_unchecked:` in muted and its words.

Verdict words: `REACHED_TARGET` ":material/flag: Reached your target",
`MAXED_OUT` ":material/check_circle: Got all they could give",
`LEFT_ON_TABLE` ":material/trending_up: Left <gap_to_limit> on the table",
`NO_DEAL` ":material/block: No deal". Floor words from `above_floor`: true
"above your floor" (green), false "below your floor" (rust).

**Sidebar** (every screen) — `GET /scenarios`, then
`GET /scenarios/{id}/summary` for each scenario.

- Logo: a keyed container (key `logo`) with a purple square holding "s", then
  "socratic-mind" (serif).
- Nav buttons "Overview" (key `nav_overview`, clears the params) and "New
  negotiation" (key `nav_new`, sets `new=1`).
- Caption "Your negotiations", then one button per scenario (key
  `nav_scenario_<id>`): label `<title>`, and under it a muted line "<date or
  'no date'> · <ready_steps> of 4 ready". The open scenario's entry has the
  lavender-row background (`type="primary"` on its button, styled).
- Footer: a popover "Your profile" (key `profile_menu`, `GET /profile`) with
  one form (key `profile_form`): text input "Display name" (key
  `profile_name`), pills "Picture" (key `profile_avatar`) showing the 8 preset
  images as a grid (each option is its image, alt text the preset's name:
  "Circle", "Triangle", "Square", "Diamond", "Half moon", "Arch", "Three dots",
  "Plus"; plus "Your picture" when `has_avatar_image`), `st.file_uploader`
  "Upload your own" (key `profile_upload`, PNG or JPEG), and submit "Save".
  Save: a picked file goes first with `PUT /profile/avatar` (the backend checks
  the size, at most 300 KB, and the type); then `PATCH /profile` with only the
  changed fields (`display_name`, and `avatar` unless a file was uploaded).
  Nothing changed: "Nothing to change yet." Success: notice "Profile saved."
  422: the sentence from `api.describe_422` (for example "Upload your own:
  That image is larger than 300 KB. Pick a smaller one."). Under it the
  caption "Practice counterpart: scripted replies. It doesn't read your
  message yet."

**Avatars** (every chat message, 40px, always through
`st.chat_message(avatar=...)`):

- coach: `/app/static/avatars/coach.png` (the purple rounded square with "s");
- you: the profile's choice: a preset `/app/static/avatars/preset-<n>.png`, or
  `"upload"`: the bytes of `GET /profile/avatar`. Default, when the choice
  can't be shown (no profile, or `"upload"` with no image): the first letter
  of `display_name` on lavender (an `api.py` SVG);
- the counterpart: a peach circle with the counterpart's initials (an `api.py`
  SVG): the first letter of the first two words, leaving out a leading "the",
  "my", "a", "an", "our" or "your" ("the client" → "C", "Dana Levi" → "DL").

**1) Overview** (no params) — the sidebar's data: the scenarios and their
summaries (the argument and try counts come from the summary).

- Header card (key `overview-header`): today's date; "Good morning." (before
  12:00), "Good afternoon." (12:00–17:59) or "Good evening."; then:
  - if the next-up scenario has a future `meeting_at`: "Your <title> is in <N>
    days." ("is today" / "is tomorrow" for 0 / 1 days), followed by "<k> steps
    left to be ready." where k = 4 − `ready_steps` ("1 step left to be ready.";
    k = 0: "You're ready.");
  - otherwise: "Pick up where you left off."
  - button "New negotiation" (primary, key `overview_new`, sets `new=1`).
- "Next up" card (key `next-up`): among the user's own scenarios
  (`is_example` false), or among the examples only when there are no others,
  the one with the nearest `meeting_at` that is still in the future; if none
  has one, the newest (highest id). This picks what to show by date only; it
  never ranks tries.
  - pill "Next up" (and "Example" for an example); `<title>`; "with <counterpart> · <date or 'no date'>";
  - the first item as big serif numbers "<start> → <target>" (target in
    purple), its name above them; the other items as one muted line
    "<name> <start> → <target>" joined by " · ";
  - a lavender panel (key `next-up-steps`): the ring "<ready_steps>/4 ready"
    (HTML, `aria-label="<ready_steps> of 4 steps ready"`) and the 4 steps with
    their marks, words and why lines;
  - when `summary.best[0].value` is not null: "Your best result so far ·
    <first item name>", a pill "<value> · above your floor" / "<value> · below
    your floor" (from `best[0].above_floor`), and a bar with markers now, floor,
    target and best (HTML, `aria-label="Now <start>, your floor <floor>, target
    <target>, best <value>"`);
  - button "Practise now" (primary, key `practise_now_<id>`: `POST
    /scenarios/{id}/attempts`, notice "New try started. Your first message
    opens the conversation.", then opens it), drawn above the card's own
    button.
- Below, a 2-column grid of the other scenarios, one card each (key
  `card-<id>`): kind pill (`kind_label` for `OTHER`) and, for an example, a
  pill "Example" (`:material/school:`, gray); `<title>`; the first
  item "<start> → <target>"; the date if it has one, otherwise "<ready_steps>
  of 4 ready".
- Every negotiation card (Next up and the grid) is clickable as a whole: one
  button per card (key `open_room_<id>`, label "Open <title>", so that is its
  accessible name) stretched over the card by CSS, keyboard-focusable with a
  visible purple focus outline, its label visually hidden; it sets
  `scenario=<id>`. There is no separate "Open the room" button. (The room has
  no negotiation cards; its tries are already buttons.)
- Empty state (no scenarios): "No negotiations yet. Start with New
  negotiation." and the "New negotiation" button.

**2) New negotiation** (`new=1`) — a set-up chat: `st.chat_message("assistant")`
for the coach, `st.chat_message("user")` for the answers, `st.chat_input`
(key `setup_input`) pinned at the bottom. One question per message; earlier
questions and answers stay visible above.

The draft lives in `st.session_state["setup"]` (the answers, the items so far,
the current step) until it is created, and is dropped then or when the user
leaves with "Overview". Every message has its avatar (see Avatars). Choice
questions show `st.pills` (key
`setup_<step>_<item n>`) and disable the chat input with the placeholder "Pick
one of the options above"; text and number questions use the chat input with
the placeholder "Type your answer…".

| Step | Coach says | Answer |
|---|---|---|
| Q1 | "Let's set this up together. What are you negotiating? Give it a short name." | text → `title`. Under Q1 only: pills "Or practise one of these:" with the seed scenarios (see "Needs the backend" below); choosing one opens its room. |
| Q2 | "Who's on the other side?" | text → `counterpart` |
| Q3 | "What kind of negotiation is it?" | pills Job terms / Purchase / Freelance, then each `kind_label` from `GET /labels`, then "Other…" → `kind` (an earlier label → `OTHER` with that `kind_label`) |
| Q3b | "What would you call it?" (only after "Other…") | text → `kind_label`, with `kind` `OTHER` |
| Q4 | "What's the first thing you want to agree on?" (item 2, 3: "What's the next thing you want to agree on?") | text → item `name` |
| Q5 | "How is it measured?" | pills Money / Days / Hours / Percent / Count, then each `unit_label` from `GET /labels`, then "Other…" → `unit` (an earlier label → `CUSTOM` with that `unit_label`) |
| Q5b | "What do you measure it in?" (only after "Other…") | text → item `unit_label`, with `unit` `CUSTOM` |
| Q6 | "Do you want more of it, or less?" | pills More / Less → `direction` |
| Q7 | "What is it now?" | number → `start_value` |
| Q8 | "And the number you're aiming for?" | number → `target_value` |
| Q9 | "One more, and it's the one most people skip: what's the least you'd accept? Below it, you'd rather walk away." with the caption "Your floor stays private. You'll see it on the track while you talk." | number → `walk_away_value` |
| Q10 | "Anything else on the table?" | pills Add another / That's it. Skipped after the 3rd item. "Add another" goes back to Q4 for the next item. |
| Q11 | "When is the real conversation?" | `st.date_input` "Date" and `st.time_input` "Time" (keys `setup_date`, `setup_time`, value 09:00) with a button "Use this date" (key `setup_date_ok`), and a pill "No date yet" (key `setup_no_date`) → `meeting_at` (the viewer's local date and time, converted to UTC by `api.py`) or none |

- Undo: under the latest of your answers in the chat (accepted or not), a
  tertiary button "Undo" (key `setup_undo`, `:material/undo:`). It goes back
  exactly one answer: the chat returns to how it was before it (that answer
  and the coach's reply are gone, earlier answers stay) and that question's
  input is open again: its pills with nothing chosen, or the chat input
  enabled (a chat input can't be prefilled). Pressing it again goes back one
  more. The page keeps a snapshot of the draft before each answer in
  `st.session_state["setup"]`; "Change something" starts a new history.
- Q3b and Q5b, before a typed label is saved: if it is close to an existing
  label (from `GET /labels`) or to a built-in word (the kind or unit words
  above), with a `difflib` ratio of at least 0.8 ignoring case, but not equal
  ignoring case, the coach asks "Did you mean <label>?" with pills "Yes,
  <label>" / "No, keep <typed>" (key `setup_confirm_<step>_<item n>`; the chat
  input is disabled meanwhile). "Yes" on a built-in word picks that kind or
  unit; "Yes" on a label picks that label; "No" keeps the text as typed. The
  text is never changed without that answer. The comparison lives in `api.py`.
- Numbers: "18000", "18,000", "18k" (×1,000), "12.5" and "1.5k" are accepted,
  with spaces around them ignored. Anything else: the coach says "'<what they
  typed>' isn't a number. Type the amount as digits, like 18,000 or 18k." and
  asks the same question again.
- After Q8 and after Q9 the page sends the item so far to `POST /items/check`
  (after Q8 with `walk_away_value` equal to `start_value`, since the floor
  comes next). On a 422 the coach says the backend's sentence and asks the
  same question again; the answer is not kept. The page itself never checks
  whether the target beats the start or the floor lies between them.
- The draft card, in a coach message (key `draft-card`): `<title>`, "with
  <counterpart> · <kind label>", a table Item / Now / Your floor / Your target
  (`st.table`, values formatted), the date or "No date yet", difficulty pills
  "Difficulty" Easy / Medium / Hard (key `setup_difficulty`, default Medium),
  and buttons:
  - "Create and open the room" (primary, key `setup_create`): `POST /scenarios`
    with `title`, `kind`, `counterpart`, `difficulty`, `items` (each with
    `name`, `unit`, `direction`, `start_value`, `target_value`,
    `walk_away_value`, and `unit_label` only for `CUSTOM`), `kind_label` only
    for `OTHER`, and, only when a date was picked, `meeting_at`. Success:
    the draft is dropped, notice "Created “<title>”.", then the room opens.
  - "Change something" (key `setup_change`): back to Q1 with every answer kept.
    Each question then shows its previous answer as a pill "Keep “<answer>”"
    (key `setup_keep_<step>_<item n>`); typing or choosing replaces it.
- A 422 at Create: the coach says it in words naming the field (the sentence
  from `api.describe_422`) and the set-up returns to that question: `title` →
  Q1, `counterpart` → Q2, `kind` and `kind_label` → Q3, item `name` → Q4,
  `unit` and `unit_label` → Q5,
  `direction` → Q6, `start_value` → Q7, `target_value` → Q8,
  `walk_away_value` → Q9, an error on a whole item → Q9 if its `type` is
  `floor_out_of_range`, otherwise Q8, `meeting_at` → Q11, `difficulty` → the
  draft card. Example: "Item 1: Your floor should be between what you have now
  (100) and your target (150). Let's fix that." followed by Q9 again.

**3) The room** (`scenario=<id>`) — `GET /scenarios/{id}`,
`GET /scenarios/{id}/summary`, `GET /scenarios/{id}/arguments`,
`GET /attempts?scenario_id=<id>`, and `GET /attempts/{id}/outcome` for each
closed try only.

- Caption "The negotiation room"; `<title>` (serif), a pill "Example" when
  `is_example`, and a peach "Edit" pill
  button (key `edit_<id>`) that opens the Edit dialog; "Talk with
  <counterpart> · <date or 'no date'> · <difficulty label>"; button "Start
  practising" (primary, key `start_<id>`: `POST /scenarios/{id}/attempts`,
  notice "New try started. Your first message opens the conversation.", then
  opens it).
- Edit dialog `st.dialog("Edit negotiation")`, kept open across reruns by a
  flag in `st.session_state`, closed by its × through `on_dismiss`. One form
  (key `edit_form_<id>`):
  - "Title" (`edit_title_<id>`), "Who's on the other side?"
    (`edit_counterpart_<id>`), "Their role" (`edit_role_<id>`), "Traits"
    (`st.multiselect` with free entries, max 5, `edit_traits_<id>`), "Date"
    and "Time" (`edit_date_<id>`, `edit_time_<id>`) with a checkbox "No date
    yet" (`edit_no_date_<id>`; checked sends `meeting_at: null`), "Context"
    (`edit_context_<id>`);
  - "Kind" (`edit_kind_<id>`, with "Other" for `OTHER`) and "Name for Other"
    (`edit_kind_label_<id>`, sent only when changed), "Difficulty"
    (`edit_difficulty_<id>`) and the items, one row per item
    (`edit_item_<n>_<field>_<id>`: Name, Unit (with "Other" for `CUSTOM`),
    Unit name (`unit_label`), More or less, Now, Your floor, Target). When `summary.tries` > 0 they are disabled
    and captioned "Locked once you've practised".
  - Button "Save changes": `PATCH /scenarios/{id}` with only the fields that
    changed (`items` as the whole list if any item changed). Nothing changed:
    "Nothing to change yet." without a call. Success: notice "Saved
    “<title>”." 422: the field sentences, then "Fix the fields above and press
    Save changes again." 409: "This negotiation already has tries, so its kind,
    difficulty and items can't change. Start a new one instead."
- Steps card (key `room-steps`): the 4 steps with their marks, words and why
  lines; the first not-done step carries a purple pill "Now"; then `st.progress` at
  `ready_steps / 4` with the text "<ready_steps> of 4 ready".
- Two columns.
  - Left, "Your arguments" with the caption "They show up as quick replies while
    you practise." and a button "Add argument" (key `add_argument_<id>`) that
    shows an inline form (key `new_argument_<id>`): text area "Your argument",
    pills "Lead with this" / "Backup" (default Backup), submit "Save". `POST
    /scenarios/{id}/arguments`; notice "Argument added." 422: the field
    sentence plus "Fix it and press Save again." 409: "A negotiation can have at
    most 10 arguments. Delete one to add another."
    One row per argument, in the backend's order (`LEAD` first): an icon
    (`:material/campaign:` for lead, `:material/notes:` for backup), the text,
    a badge "Lead with this" (green) or "Backup" (lavender), and a popover
    (icon `:material/more_horiz:`, key `argument_menu_<argument id>`) with
    "Edit" (an inline form, key `edit_argument_<argument id>`: text area "Your
    argument", the priority pills, "Save"; `PATCH /arguments/{id}`; notice
    "Argument saved.") and "Delete" (key `delete_argument_<argument id>`;
    `DELETE /arguments/{id}`; notice "Argument deleted.").
    Empty state: "No arguments yet. Write the two or three things you most want
    them to hear."
  - Right, "Your numbers" with the caption "To change these, use Edit (before
    your first try).": per item its name, then "Now", "Your floor", "Target"
    as serif numbers, and a bar (HTML, `aria-label="Now <start>, your floor
    <floor>, target <target>"`) on a soft gradient rail, with ticks and labels
    for now, floor and target and no dot.
    Then "The other side": a peach monogram (key `monogram-<id>`), the
    counterpart, the role (if any) and one badge per trait, and the caption "The
    AI counterpart will play them this way (EX3). The scripted one ignores it."
- "Your tries": one chip-like button per try in creation order (key
  `try_chip_<attempt id>`, opens the try): "Try N · <first item agreed> · above
  your floor" / "… · below your floor" for a DEAL (from `/outcome`), "Try N ·
  no deal" for a NO_DEAL, "Try N · in progress, round R" for an ACTIVE try. A
  button "See all and compare" (key `all_tries_<id>`, sets `view=tries`). With
  no tries: "No tries yet. Start practising to make your first one."
- A muted danger section (key `danger-<id>`) with "Delete negotiation" (key
  `delete_scenario_<id>`): `DELETE /scenarios/{id}`; notice "Deleted
  “<title>”.", then Overview. 409: "This negotiation already has tries, so it
  can't be deleted. Delete its tries first."

**4) Practice chat** (`attempt=<id>`, status `ACTIVE`) — `GET /attempts/{id}`,
`GET /scenarios/{scenario_id}`, `GET /scenarios/{scenario_id}/arguments`,
`GET /attempts?scenario_id=` (for try numbers).

- Back button "← The room" (tertiary, key `back_<attempt id>`); `<title>`
  (serif); "Try N · with <counterpart> · <difficulty label>"; at the right
  "Round R" and, while R < 8, "End whenever you're ready", from R = 8 "<k>
  rounds left" with k = `max_rounds` − `rounds_used` (the current round
  counts; "1 round left").
- "The track" card (key `track`), caption "How far their offer has moved toward
  your target". Per item: its name; "On the table <latest offer>"; "+<change>
  this round" or "−<change> this round" (the latest offer minus the one before,
  as numbers, display only) or "no move yet" (no earlier offer, or no change);
  a bar from start to target (HTML, `aria-label="Now <start>, your floor
  <floor>, target <target>, offers <o1>, <o2>, …, on the table <latest>"`) with
  ticks for now and target, a dashed floor tick, short muted ticks for earlier
  offers, the 10px purple dot for the current one, and the fixed labels "Now", "Your floor", "Target". Then one
  sentence: "Every offer is above your floor." / "<k> of <n> offers are below
  your floor." (from `above_floor`), followed by "They moved on <m> of <n>
  items this round." or "They didn't move this round." Before the first round:
  "No offer yet. Send your first message."
- The conversation, oldest first, every message a `st.chat_message` with its
  avatar. Before each round a divider "ROUND R" (fixed words, key
  `round-<round id>`).
  - Your message: `st.chat_message("user")` with your avatar on the right and a
    lavender bubble (container key `you-<round id>`), and under it a small tertiary button "Try a different
    answer here" (key `branch_<round id>`) that opens the dialog "Try a
    different answer": text area "Your new answer for round <number>" (key
    `fork_text_<round id>`), button "Branch from here" (key
    `fork_submit_<round id>`): `POST /attempts/{id}/fork`; notice "New try
    branched from Try N at round <number>.", then the new try opens. The dialog
    stays open through a session flag, closed by × via `on_dismiss`.
  - Their message: `st.chat_message("assistant")` with the counterpart's
    avatar, left-aligned (container key `them-<round id>`), with the
    counterpart's name, the `counterpart_message` (null: "No
    reply was saved for this round."), and one small chip per item: round 1
    "<item> <value>"; later rounds "<item> +<change>" / "<item> −<change>" or
    "<item>, no move".
- Above the input, the "On the table" card (key `on-the-table`): "Done
  talking?", buttons "Walk away" (key `walk_<attempt id>`, `{"outcome":
  "NO_DEAL"}`, notice "You walked away.") and "Accept this offer" (primary, key
  `accept_<attempt id>`, `{"outcome": "DEAL"}`, notice "You accepted the
  offer."); then the Outcome opens. Before the first round the card says
  "Nothing on the table yet." and shows only "Walk away". A 409
  shows the backend's sentence plus its next step (from `api.py`).
- `st.pills("Your arguments:", …)` with the argument texts in the backend's
  order (key `argument_pick_<attempt id>_<rounds_used>`); hidden when there are
  none. Choosing one sends its text at once.
- `st.pills("Not sure what to say? Try one:", …)` (key
  `tactic_<attempt id>_<rounds_used>`), sending at once:

  | Pill | Message sent |
  |---|---|
  | "Ask for their range" | "Before we go further, what range do you have in mind?" |
  | "Anchor with a reason" | "Given what I bring to this, I'm aiming for my target, and I can explain why it's fair." |
  | "Propose a trade" | "If you can move on this, I can be flexible on something that matters to you." |
  | "Ask what would make it possible" | "What would need to happen for you to say yes to my number?" |

- `st.chat_input` "Your reply to <counterpart>…" (key `reply_<attempt id>`):
  `POST /attempts/{id}/rounds` with exactly `{"user_message": …}`.
- When `rounds_used` equals `max_rounds`, the input and both pill rows are
  replaced by "That's 10 rounds. Accept the offer or walk away."

**5) Outcome** (`attempt=<id>`, status `DEAL` or `NO_DEAL`) — `GET
/attempts/{id}`, `GET /attempts/{id}/outcome`, the parent's outcome when the
try is a fork and its parent is closed, `GET /scenarios/{scenario_id}`,
`GET /attempts?scenario_id=` (for the tree), and `/outcome` for every other
closed try in the tree.

- Button "Back to the conversation" (tertiary, key `back_chat_<attempt id>`,
  sets `view=chat`). That read-only view shows the track and the conversation
  (with "Try a different answer here") but no input, pills, Walk away or
  Accept, and a button "See the outcome" (key `to_outcome_<attempt id>`).
- Caption "Try N · Deal after <rounds_used> rounds" / "Try N · No deal after
  <rounds_used> rounds" ("1 round").
- Serif headline "You closed at <first item agreed>." or "No deal this time."
- One factual sentence built only from `above_floor` and the verdicts, joining
  the parts that apply: "<k> of <n> items closed above your floor."; "You
  reached your target on <a>.", "You got all they could give on <b>.", "They
  had room left on <c>." For a NO_DEAL: "You walked away, so nothing was
  agreed."
- Card "Revealed: where their line was" (key `revealed`): per item its name,
  then a bar (HTML, `aria-label="Now <start>, your floor <floor>, target
  <target>, their line <limit>, you closed at <agreed>"`) on a scale from start
  to whichever of target and limit lies further: the room they had shaded from
  your value up to the hidden limit, a solid green line labelled "Their line
  <limit>", the floor tick, ticks for now and target, this try's value as the
  10px purple dot, and, for a fork whose parent is closed, the parent's value
  as a muted tick labelled "Try P <value>".
  One factual sentence, no claims about why: "Their line was at or past your
  target on <x> of <n> items." (from `target_was_reachable`).
- A table Item / You wanted / You got / Their line / Result (`st.columns`
  rows): `name`, `target_value`, `agreed` or "—", `hidden_limit`, the verdict
  words with their icon.
- Buttons "Practise again" (primary, key `again_<attempt id>`: `POST
  /scenarios/{scenario_id}/attempts`, then the new try opens) and "Try a
  different answer" (key `branch_pick_<attempt id>`): a dialog "Try a different
  answer" with pills "Which round?" 1…`rounds_used` (key
  `fork_round_<attempt id>`), the text area "Your new answer for round
  <number>" and "Branch from here", as in the chat. With 0 rounds the button is
  absent (there is nothing to branch from).
- "Your tries": the tree (also the whole of `view=tries`, with a back button
  "← The room"). Tries with no parent by id, each followed depth-first by its
  forks by id; a fork is indented one step per level (at most 4) with a
  connecting line on its left (container keys `try-<attempt id>`, CSS by
  `st-key-try-` and depth). Each card:
  - header "Try N · Deal · <rounds_used> rounds", "Try N · No deal ·
    <rounds_used> rounds" or "Try N · In progress · round R";
  - a fork: "from Try P, round <forked_at_round>", and when its message for
    that round differs from the parent's, "You tried instead:" followed by that
    message as a quote;
  - a closed try: one line per item "<name> <agreed or —> · <verdict words>";
  - this try: a badge "you're here";
  - a button "Open" (closed) or "Continue" (ACTIVE), key
    `open_attempt_<attempt id>`.
  No "best try" badge and no ordering by result.
- Button "Delete this try" (key `delete_attempt_<attempt id>`): `DELETE
  /attempts/{id}`; notice "Deleted Try N.", then the room. 409: "Delete the
  tries branched from this one first."

**States and errors** (every screen)

- Backend down (connection refused or connect timeout, at `GET /health` at the
  top of every run or on any later call): `st.error("Can't reach the backend at
  <BACKEND_URL>. Start it, then reload this page.")`, then `st.stop()`.
- A slow read: "The backend took too long to answer. Reload the page to try
  again."
- Lost reply after a write that sent a message (a round or a fork): "Your
  message may have been saved. Reload the page to check before sending it
  again." After any other write: "Your change may have been saved. Reload the
  page to check before trying again."
- A failed send: the error, then the text shown back in a text area "Your
  unsent message" (key `unsent_<attempt id>`) with a button "Send again" (key
  `resend_<attempt id>`). Nothing typed is lost.
- 404 on the open scenario or try: "That negotiation no longer exists. Pick
  another one from the sidebar." or "That try no longer exists. Open the
  negotiation to see the others.", and the params are cleared.
- Any other unexpected status: "Something went wrong (HTTP <status>). Reload
  the page and try again."

**Needs the backend** (not built; do not work around it in the frontend)

- The default avatar should be the initial on lavender, but the backend's
  default `avatar` is `preset-1`, and there is no way to tell "never chosen"
  from "chose preset 1". Until the backend has an id for "initial" (or a null
  default), a new profile shows preset 1; the initial is shown only when the
  choice can't be shown.

- Q1's "Or practise one of these:" needs to know which scenarios are the seeds.
  The API has no way to say so: no `is_seed` field and no filter. Until it
  does, the pill row is left out (matching seed titles in the frontend would
  copy backend data and break when a seed is renamed).
