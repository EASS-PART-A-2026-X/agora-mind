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
    User((User)) --> React[React frontend]
    User --> Streamlit[Streamlit frontend]
    React --> Backend[FastAPI backend]
    Streamlit --> Backend
    Backend --> DB[(SQLite volume)]
    Backend --> AI[AI service<br/>FastAPI + Pydantic AI]
    AI --> Model[Gemma, Gemini or Groq]
```

| Service | Responsibility | Stores data |
|---|---|---|
| [`backend/`](backend/) | Every rule and all the data: offers, hidden limits, outcomes | Yes, the only one |
| [`ai-service/`](ai-service/) | Writes replies, rates arguments, writes the coach's review. Not reachable from outside | No |
| [`frontend/`](frontend/) | The Streamlit interface built for the course | No |
| [`frontend-web/`](frontend-web/) | The React interface used in the live demo | No |

**The model writes words; code decides numbers.** The AI service rates each
argument as strong, fair or weak. The backend then decides whether the offer
moves and by how much. The hidden limit is never sent to the model, and every
model answer is validated before it is saved.

## Quick start

You need Docker with Compose v2 and
[Docker Model Runner](https://docs.docker.com/ai/model-runner/), which runs the
Gemma model locally. No account, key or `.env` file is needed.

```sh
git clone https://github.com/EASS-PART-A-2026-X/agora-mind.git
cd agora-mind
docker model pull ai/gemma3-qat:4B
docker compose -f compose.yaml -f compose.model.yaml -f compose.web.yaml up --build -d --wait
```

| Open | Address |
|---|---|
| React app | http://localhost:8503 |
| Streamlit app | http://localhost:8501 |
| API documentation | http://localhost:8000/docs |

The first start adds three example negotiations. To stop, run the same command
with `down` in place of `up --build -d --wait`. Your data stays in the
`agora-mind_backend-data` volume; `down -v` deletes it.

To use Gemini, run without Docker, or back up your data, see the
[runbook](docs/runbook.md). It also explains how to keep data from before the
project was renamed from `socratic-mind`. Every setting is listed in
[`.env.example`](.env.example).

## Tests

The service tests need [uv](https://docs.astral.sh/uv/) or Node 22.12+. They call
no model and need no key.

| Suite | Command | Passed |
|---|---|---:|
| Backend | `cd backend && uv run pytest` | 891 |
| AI service | `cd ai-service && uv run pytest` | 400 |
| Streamlit frontend | `cd frontend && uv run pytest` | 394 |
| React frontend | `cd frontend-web && npm ci && npm test` | 45 |

The browser tests run only on an isolated stack with its own ports and an
in-memory database. Here the AI service gives
[scripted answers](deploy/ci/scripted_model.py), so no model is needed:

```sh
export E2E_MODEL=deploy/ci/compose.yaml
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f "$E2E_MODEL" up --build -d --wait
(cd frontend && uv run playwright install chromium && uv run pytest e2e --base-url http://localhost:8601)
scripts/check-recovery.sh
docker compose -p agora-e2e down -v
```

| Browser suite | Passed |
|---|---:|
| Streamlit | 52 |
| React | 21 |

The recovery check passes with the scripted answers and with local Gemma.

### Continuous integration

| Workflow | Runs | Checks |
|---|---|---|
| [CI](.github/workflows/ci.yml) | On every pull request and push to `main` | Lint and tests for each service, the full stack from a clean checkout, and a dependency audit |
| [Extended checks](.github/workflows/extended.yml) | By hand, from the Actions tab | Browser tests, service recovery, and the protected demo's security and load check |

## Failure and recovery

If the AI service fails, the message is not sent, nothing is saved, and your text
stays ready to send again. Closing a try, past results and all other data keep
working.

| Stop or break | What the user sees | Recovery |
|---|---|---|
| AI service | "The AI counterpart is unavailable, so your message was not sent. Try again in a minute." | `docker compose start ai-service`, then send again |
| Backend | A message that the server can't be reached | Start it and reload. The data is in the volume |
| Model writes an invalid reply | A fixed, safe reply with the backend's own offer | None needed |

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

- Keys live only in the git-ignored `.env` and are passed only to the AI service.
- User text is treated as data. A successful prompt injection could make the
  counterpart concede sooner, but never beyond its hidden limit.
- Containers run as a non-root user with no extra privileges, and local ports are
  open to this computer only.
- [Analytics](docs/analytics.md) are off by default. When on, they send counts and
  categories, never what the user typed.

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
| EX3 | Continuous integration | [Workflows](#continuous-integration). Green on `main`: [31 December 2026](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/runs/53004135841), commit `46df5c6`. [All runs](https://github.com/EASS-PART-A-2026-X/agora-mind/actions/workflows/ci.yml?query=branch%3Amain) |
| EX3 | Three merged upstream pull requests | [Four merged](#open-source-contributions) |
| EX3 | Narrated product demo in English | Pending |
| EX3 | Individual understanding note | Pending |

The tests above ran on 31 December 2026 on macOS with Docker, on
the revision that contains this README. The submitted versions of the first two assignments are tagged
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
- Practice needs a running model. Without one, the app is read-only.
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
