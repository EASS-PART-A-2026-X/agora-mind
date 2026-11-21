# Project proposal: socratic-mind (negotiation training)

**Project name:** socratic-mind
**Tagline:** Practise a real negotiation against a counterpart with real limits.

Originally a Socratic critical-thinking app; pivoted in Nov 2026 to negotiation training.
<!-- TODO: add "with the instructor's approval" only after the approval is confirmed. -->

## 1. What is the purpose?

socratic-mind lets a person rehearse a negotiation they are about to have: a salary and job terms, a purchase, or a freelance price. They describe the situation and the items under negotiation, each with a starting point and a target, then negotiate in a chat of up to 10 rounds against an AI counterpart. At any round they can fork the conversation ("what if I had answered differently?") without losing the original. When they close, they get feedback built on numbers the code computes: what was agreed, what the counterpart would really have accepted, and how much was left on the table.

## 2. What problem does it solve?

- **Negotiations are rare and high-stakes.** Most people negotiate a salary or a large purchase a few times in their life, with no chance to practise and no way to know afterwards whether they could have got more.
- **Chatbot feedback is vague and agreeable.** A general-purpose chatbot tends to praise whatever the user did, and its judgement can't be checked. Here the counterpart has hidden limits fixed in the database before the conversation starts. Whether the user "left money on the table" is a comparison of stored numbers, not an opinion.

## 3. How does it satisfy the course requirements (EASS)?

Three services, run together with `compose.yaml`. The browser talks only to the frontend, the frontend talks only to the backend, and only the backend calls the AI service and touches the database.

### 3.1 Frontend (`frontend`, port 8501)

- Streamlit.
- The user creates or picks a scenario, chats round by round with a visible counter ("Round 3 of 10"), forks from any past round, closes with a deal or no deal, and reads the outcome per item.
- Handles loading, empty, error and success states explicitly, and keeps the user's typed message if the backend or the AI service is unavailable.
- Health check: `GET /_stcore/health`. Covered by a Playwright browser test.

### 3.2 Backend (`backend`, port 8000)

- FastAPI with Pydantic request and response schemas (`extra="forbid"`), SQLModel tables never returned directly.
- The only owner of storage: SQLite on a Docker named volume, so data survives container removal.
- **Owns every rule:** draws each item's hidden limit when a scenario is created (the range depends on the difficulty), numbers the rounds, enforces the 10-round cap, creates forks, accepts or refuses a deal against the hidden limits, and computes each item's verdict.
- Never returns a hidden limit before the attempt is closed.
- Health check: `GET /health`. EX1 delivers this service alone, with tests and a Dockerfile.
- Calls the AI service over HTTP on the internal Docker network (`http://ai-service:8001`).

### 3.3 AI service (`ai-service`, internal port 8001)

- A stateless FastAPI service running a Pydantic AI agent. No database access; port 8001 is not published to the host.
- Health check: `GET /health`.
- **It only proposes.** It writes the counterpart's next message. It can't close an attempt, accept a deal or change a number. The backend decides all of that.

## 4. AI contract (sketch)

`POST /counterpart-reply`. The backend sends the scenario, the item list and the rounds so far. For each item it also sends a **hint band** (for example "firm" or "some room left"), never the hidden limit itself.

The response is a strict Pydantic schema:

- `message: str`: the counterpart's reply, at most 2000 characters.
- `stance: Stance`, a fixed enum: `OPENING`, `HOLDING`, `CONCEDING`, `READY_TO_CLOSE`, `WALKING_AWAY`.
- `proposed: list[{item_id: int, value: float}]`: optional values the counterpart offers.

The backend validates every reply before saving it. A proposed value outside the range the hidden limit allows is dropped, and the message is saved without it. A reply that doesn't match the schema is not saved, and the user sees a handled error. The model never sees the limits, so it can't reveal them.

**Deals come from the counterpart's offers.** From EX3, a `DEAL` may only accept the counterpart's latest proposed values stored on the server, so the user can't declare a deal the counterpart never offered. (In EX1 the client declares the agreed values itself, so the hidden limits keep practice meaningful but are not a security boundary against the user.)

### Two more AI tasks

**`POST /extract-scenario`: from a description to a draft scenario.**

- Input: the user's free text, e.g. "my manager offered 18k, I want 21k and a fourth remote day".
- Output: a draft shaped like `ScenarioCreate` (title, kind, counterpart, context, items with unit, direction, start and target), plus a list of missing fields.
- The backend, not the model, decides what is still missing: it validates the draft against `ScenarioCreate` and builds the missing-fields list from the validation errors. The model's own list is only a hint. Nothing is saved until the user has filled the gaps and confirmed the draft in the frontend.

**`POST /feedback`: comments on an outcome the code already computed.**

- Input: the outcome rows computed by the backend (per item: verdict, agreed value, target, revealed limit) and the attempt's rounds.
- Output: per item `{item_id, verdict, comment}`, plus a short `summary`.
- The backend rejects the feedback if any returned `verdict` differs from the verdict it computed, or if an `item_id` is missing or unknown. The model explains the numbers; it never decides them.

## 5. Code tests vs. model evaluation

- **CI tests (code correctness):** run in GitHub Actions against pydantic-ai `TestModel`, with no network calls, keys or cost. They check schemas, the round cap, forks, the close rules, that limits never leak, 422/404/409 answers, and a Compose smoke test. They don't measure negotiation quality.
- **Model evaluation (task quality):** run separately against a local model on a fixed set of scripted negotiations. Checks include: the counterpart never proposes a value beyond the limit, never states a number it shouldn't know, and stays in character over 10 rounds. Results go in the README with the date and the model used.
- **Extraction accuracy (`/extract-scenario`):** a fixed set of written descriptions with the expected scenario for each. The checks: are kind, units, directions, start and target values correct; are the missing fields reported when the text doesn't give them; are no values invented that the text doesn't contain.
- **Feedback verdict consistency (`/feedback`):** a fixed set of closed attempts with known outcome rows. The checks: does every returned verdict equal the computed one (the backend would reject it otherwise, so this measures how often a reply is rejected); does a comment state a number other than the given ones.
- **Resource limits:** `UsageLimits` caps requests and tokens per round.

## 6. Failure handling

- When the AI service is stopped (`docker compose stop ai-service`), scenarios, attempts, history, forks, close and outcome keep working. Sending a round returns a handled 503. The user's message is kept in the page so they can resend it.
- A slow or invalid AI reply is never stored half-way: the round either gets a validated counterpart message or none.
- No automatic retries. Errors are shown as a sentence with a next step, never a traceback.

## 7. Product analytics (PostHog), without personal data

The backend sends events with a random per-browser id. It never sends names, message text, scenario titles or context, or any negotiated values.

| Event | Properties |
|---|---|
| `scenario_created` | `kind`, `difficulty`, `item_count` |
| `attempt_started` | `kind`, `difficulty` |
| `round_sent` | `round_number` |
| `attempt_forked` | `from_round` |
| `attempt_closed` | `outcome` (`DEAL`/`NO_DEAL`), `rounds_used` |
| `outcome_viewed` | count of items per verdict |

These answer product questions without content: do people finish attempts, how many rounds they use, and whether forking leads to better verdicts.

## 8. Free deployment

The three services are deployed as containers on a free hosting tier. Only the frontend gets a public URL; the AI service stays internal, and the backend keeps its SQLite file on a persistent volume.
<!-- TODO: name the host and its free-tier limits once chosen; don't state them before they are checked. -->

## 9. Per-user ownership before public deployment

Before any public deployment, every scenario and attempt belongs to an **owner token**:

- The frontend creates a random token on a user's first visit, keeps it in that browser, and sends it to the backend with every request.
- The backend stores the token with every scenario and attempt it creates. It returns and changes only the records that belong to the caller's token: a request for someone else's record answers 404, as if it didn't exist. Lists contain only the caller's records.
- So nobody sees another user's salary, prices or messages. The token identifies a browser, not a person, and it is never sent to PostHog.
