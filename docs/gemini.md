# Gemini Flash-Lite with local Gemma fallback

Gemini writes the counterpart's reply, rates the latest argument and writes
the coach review. The backend still decides every offer, concession and
outcome. No backend or frontend code changes are required.

The default is `google:gemini-3.5-flash-lite`, a stable model in
[Google's model documentation](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite).
Override `GEMINI_MODEL` if your account uses a different Flash-Lite version.
`deploy/compose.google.yaml` configures Google **login**, not the model.

## Design

1. Normal requests use Gemini with native JSON output, minimal thinking and
   bounded output: 512 tokens for assessment/reply, 1,600 for feedback. The
   existing output validators, two validation retries and usage limits apply.
2. Replies address the latest message in the context of earlier rounds. The
   prompt asks for a concrete detail, a practical response and natural short
   sentences. For Flash-Lite, a non-final reply to a substantive message must
   share a content word with that message, excluding the exact offer quote.
   This catches generic acknowledgements; it is a lexical check, not proof
   that the reply understood the argument. The existing repeat checks apply.
3. An HTTP 429 from Google switches the same request to local Gemma once.
   Later requests go directly to Gemma for 60 seconds by default, then try
   Gemini again. `AI_QUOTA_COOLDOWN_SECONDS` changes the pause.
   A retry delay sent by Google replaces the default (at most 24 hours). Google can
   limit requests per minute, tokens per minute or requests per day, so a
   429 does not permanently disable the cloud model. See
   [Google's quota documentation](https://ai.google.dev/gemini-api/docs/rate-limits).
4. Reaching the app's own daily cap routes subsequent requests directly to
   Gemma until the next UTC day. The cap counts cloud **agent runs**, not
   negotiation rounds or individual provider requests: from round 2, a round
   normally uses an assessment and a reply, and validation retries can use
   additional provider requests. It is an in-memory guard and resets on
   restart; it does not guarantee free-tier use or a particular bill.
5. With `AI_FALLBACK_ON_OVERLOAD=1` and a local fallback configured, a Google
   HTTP 503 can retry Gemini before handing the same request to Gemma.
   `AI_BUSY_RETRIES` allows 0–2 extra attempts (default 0). The demo sets 2:
   at most three Gemini attempts, with waits of 0.35 and 0.75 seconds plus
   0–0.1 seconds of jitter. A recovered request stays on Gemini and does not
   start the overload cooldown. Only exhausted 503 retries start it. New requests use
   Gemma for `AI_BUSY_COOLDOWN_SECONDS` (default 60), then try Gemini again.
   This cooldown is independent of quota and does not spend more cloud runs.
   The demo overlay enables this mode. Outside that opt-in mode, the existing
   single 503 retry after 0.25 seconds remains, with shared request/token limits.
   Other failures keep the existing error behavior. Invalid output does not
   switch providers: reply/assessment retain their existing safe handling,
   and invalid feedback remains an error. Bad credentials, timeouts and other
   provider statuses remain errors. A failed local fallback is also an error,
   without looping back to Google. All handoffs share the existing total deadline.
6. Local fallback uses Gemma's existing conversation, topic classifier,
   assessment and feedback schemas and validators. Each request has its own
   model context; it cannot change the provider of an in-flight request.
   Feedback records the model that actually wrote it. Health reports the
   model selected for the next request, without sending a model request.

Google deadlines are 10 / 12 / 25 seconds for assessment / reply / feedback,
including all overload retries and waits. Assessment and reply previously used
5 / 8 seconds, which rejected a real synthetic assessment at its short cutoff.
The complete cloud-to-local handoff has one 30 / 45 / 120-second deadline.
The Compose overlay enables the existing longer waits in the backend and
frontend, keeping them outside the service's deadline. Returning to Gemma
can be slower, particularly when it has to load the model.

The points above describe the Gemini → Gemma handoff, which is unchanged when
`AI_BACKUP_MODEL` is not set.

## Full chain: Gemini → Groq → local Gemma

Setting `AI_BACKUP_MODEL=groq:<model-id>` turns the chain on for `/reply`,
`/assess` and `/feedback`. Providers are tried one at a time. Each provider gets
one bounded stage per request; short HTTP failures can retry inside that stage.

| Setting | Meaning | Default |
|---|---|---|
| `AI_MODEL`, `GOOGLE_API_KEY` | the primary; must be `google:` | required |
| `AI_BACKUP_MODEL` | the first backup; must be `groq:` | empty: chain off |
| `GROQ_API_KEY` | without it Groq is skipped, with a warning at startup | empty |
| `AI_FALLBACK_MODEL`, `OLLAMA_BASE_URL` | local Gemma: an `ollama:` Gemma tag, not `-cloud`, on a local host | empty: no local backup |
| `AI_LOCAL_INFERENCE` | `1` on **all three services**, so they wait long enough for Gemma | `0` |
| `AI_QUOTA_COOLDOWN_SECONDS` / `AI_BUSY_COOLDOWN_SECONDS` | Gemini's cooldown after a quota error / any other temporary failure | 60 / 60; demo uses 15 for temporary failures |
| `AI_BACKUP_COOLDOWN_SECONDS` / `AI_LOCAL_COOLDOWN_SECONDS` | Groq's / local Gemma's cooldown | 60 / 15 |
| `AI_BACKUP_BUSY_COOLDOWN_SECONDS` | Groq's cooldown for temporary failures, separate from quota and configuration errors | inherits `AI_BACKUP_COOLDOWN_SECONDS`; Compose sets 15 |
| `AI_PRIMARY_TIMEOUTS` / `AI_BACKUP_TIMEOUTS` | the most seconds Gemini / Groq may use, as `assess,reply,feedback` | `8,9,25` / `5,6,20` directly; Compose sets `10,12,25` / `5,6,20` |
| `AI_BUSY_RETRIES` | extra Gemini tries on a 503, inside Gemini's own share | 0 |
| `AI_BACKUP_RETRIES` | extra Groq tries on a 408, 498 or 5xx, inside Groq's own share | 0 directly; Compose sets 1; maximum 1 |
| `AI_DAILY_REQUEST_LIMIT` | cloud runs per UTC day, Gemini **and** Groq together; then only Gemma | no cap |

`openai/gpt-oss-20b` and `openai/gpt-oss-120b` were the production text models in
[Groq's model list](https://console.groq.com/docs/models) with no shutdown date
in its [deprecations](https://console.groq.com/docs/deprecations) on 29 December
2026. The Llama models that page still listed had already been shut down. Check
your account's limits; Groq's free plan is small.

**What moves on**

| Failure | Gemini | Groq |
|---|---|---|
| 402, 429, 408, 498, 5xx, no connection, timeout | next provider + cooldown | next provider + cooldown |
| 401, 403, 404, missing key | error, 500 | next provider + cooldown |
| 400, 413, 422 (request rejected) | error, 500 | error, 500 (a 413 or 400 marked as a rate limit moves on) |
| Invalid output after the retries, or a refusal | stays: safe reply, `WEAK`, or 502 for feedback | the same |
| The run's own token/request budget used up | 429 | 429 |

A wrong Gemini key stays visible instead of being hidden by a backup. A wrong
Groq key is logged (`reason=misconfigured`) but does not block Gemma. Every
provider, Gemma included, passes the same validators, and only the backend
decides offers.

With `AI_BACKUP_RETRIES=1`, a short Groq HTTP failure gets one retry after
0.35–0.45 seconds, with the same agent-run usage limits and time allowance.
A `Retry-After` up to one second is respected before retrying; a longer one
hands off immediately and pauses Groq for the requested duration. Quota,
authentication and rejected requests are never retried, nor are connection
failures or a spent stage deadline. If the retry fails, Gemma remains the last
backup. The Groq SDK's own retry loop stays disabled.

When every provider fails, the caller gets the last failure as the existing
contract error (500, or 504 for a timeout). While all are cooling down the
answer is an immediate 500; 429 if only the daily cap is in the way. The
backend shows each of these as a 503 and writes nothing.

**Cooldown.** A provider's own `Retry-After` (or Google's `retryDelay`) wins over
the default, bounded to 1 second – 24 hours; afterwards it is tried again. The
state is in the process's memory: a restart clears it, and with several workers
each one learns about a failed provider separately, so up to one request per
worker is spent on it (the daily cap is counted per worker too). The image runs
one worker.

The demo now retries Gemini after a 15-second temporary-failure cooldown.
Groq uses the same short temporary cooldown through the Gemini Compose overlay.
Quota errors without a provider delay still pause for 60 seconds; explicit
provider delays take precedence, including delays longer than 15 seconds.
This avoids treating a short overload like a full minute of cloud downtime.

**Time.** One budget covers the whole chain: 30 / 45 / 120 seconds for assess /
reply / feedback, inside the backend's 33 / 48 / 125. Assess and reply together
stay under 76.5 seconds; the Streamlit page waits 105 for a round, the React one
110. A cloud provider gets its limit above or an equal share of what is left,
whichever is shorter; Gemma gets all the rest. The Groq and Ollama SDKs' own
two retries are turned off here, and the Google client makes none.
Without `AI_LOCAL_INFERENCE=1` the budget is 5 / 8 / 25 seconds, too little for
Gemma; the service warns about it at startup.

**Docker.** `compose.gemini.yaml` passes `AI_BACKUP_MODEL` and `GROQ_API_KEY`
from the environment file in use: `.env` for the local app, `deploy/.env.demo`
for the demo. Empty or missing, the chain stays off. The optional
`AI_BACKUP_COOLDOWN_SECONDS`, `AI_BACKUP_BUSY_COOLDOWN_SECONDS`,
`AI_LOCAL_COOLDOWN_SECONDS`, `AI_PRIMARY_TIMEOUTS`, `AI_BACKUP_TIMEOUTS` and
`AI_BACKUP_RETRIES` are also passed, so private environment settings take effect
after recreating the AI container. Primary waits of 10 / 12 / 25 seconds avoid
the chain's former 8 / 9-second assessment/reply cutoffs. The total deadlines
remain unchanged; after two cloud timeouts Gemma has about 27 seconds for a
reply, so a slow local reply can still time out.

**Logs.** `provider unavailable: model=… reason=…`, `skipping provider: model=…
reason=cooldown|daily_cap`, and `finished: route=primary|backup|local-fallback
model=… elapsed_ms=…`. Never prompts, messages, provider bodies or keys.

**Status, 29 December 2026.** Besides the unit tests, a two-round try with
feedback passed on the e2e stack with real Gemini, with real Groq (Gemini
refused), and with real Gemma (both clouds refused, then both hanging until
their timeouts). Gemma's replies took 12-29 seconds. After both clouds time out
it has about 30, so a slow reply can still end in a 504. These are single runs:
the quality of Groq and of local Gemma **in this chain** has not been measured
with the evals.

## Diagnosing intermittent 503s

Google distinguishes 503 temporary service overload from 429 rate/quota errors
and recommends bounded retries with backoff:
[API errors](https://aistudio.google.com/docs/api-errors).
The provider attempt log records the endpoint, selected model, attempt number,
HTTP status and elapsed milliseconds. Known provider messages become only
`high_demand` or `overloaded`; everything else is `unknown`. The raw error body,
prompt, answer and key are never included in this diagnostic log. A 200 is a
successful agent run; internal output validation may involve more than one
provider request, still counted in the shared usage budget.

Read these logs without calling a model or changing records:

```sh
docker logs --timestamps --since 1h agora-demo-ai-service-1 2>&1 | rg 'provider_attempt:|retrying Google|switching to local model|finished: route='
```

On 29 December, three tiny direct `generateContent` requests from the running
AI container all returned 200 (849, 515 and 5,591 ms). They bypassed the React
site, Vercel and the tunnel, with no user content or application record writes.
This confirms current key/model connectivity, not the historical failure rate
or Google's internal cause. The old AI container's logs were lost when it was
recreated; the retained backend log contains two failed round requests and one
successful one, insufficient to measure provider reliability. Do not infer
quota exhaustion from those backend 503s. The new attempt logs let the next
incident distinguish explicit Google 503s, slow requests and fallback use.
An additional synthetic request through the actual AI assessment endpoint
hit the former 5-second timeout (504), while a reply succeeded on Gemini in
7.05 seconds. The backend maps AI-service timeouts to its generic 503, so a
503 shown by the website is not sufficient evidence of a Google overload.
The cloud deadlines were increased to 10 / 12 seconds while preserving the
30 / 45-second total handoff deadlines. A timeout still returns a clear error;
it does not trigger quota/overload fallback.
After applying the revised settings, one more synthetic assessment returned
200 on Gemini in 1.64 seconds. This verifies the deployed path and settings,
not a statistically established latency or availability improvement.
The pinned Google provider does not enable SDK retry options by default, so
the application retry policy does not multiply a second configured SDK loop.

## Configure and run

Add your key privately to the repository's ignored `.env` file, never to chat
or a tracked file:

```dotenv
GOOGLE_API_KEY=your-private-key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_DAILY_REQUEST_LIMIT=200
AI_QUOTA_COOLDOWN_SECONDS=60
AI_FALLBACK_ON_OVERLOAD=1
AI_BUSY_RETRIES=2
AI_BUSY_COOLDOWN_SECONDS=15
```

Keep the existing local Gemma overlay and add the Gemini overlay **last**:

```sh
docker compose -f compose.yaml -f compose.model.yaml -f compose.gemini.yaml up --build -d --wait
curl --fail http://localhost:8000/health
```

Gemma continues using Docker Model Runner through `model-bridge`; no new
local model installation is necessary. The Gemini overlay grants the AI
service outbound access, passes only the required provider settings and does
not publish an AI-service port. Negotiation context is sent to Google while
Gemini is selected.

For an existing **native Ollama** installation instead, set
`GEMMA_FALLBACK_MODEL=ollama:gemma3:4b` in `.env` (matching `OLLAMA_MODEL` if
you changed it), and use:

```sh
docker compose -f compose.yaml -f compose.native-ollama.yaml -f compose.gemini.yaml up --build -d --wait
```

Without Docker, configure the AI-service process with
`AI_MODEL=google:gemini-3.5-flash-lite`, `GOOGLE_API_KEY`,
`AI_FALLBACK_MODEL=ollama:gemma3:4b`,
`OLLAMA_BASE_URL=http://localhost:11434/v1` and
`AI_DAILY_REQUEST_LIMIT=200`. Set `AI_LOCAL_INFERENCE=1` on **all three
services** and restart them. Only a local Gemma fallback is supported; an
external Ollama URL is rejected when a handoff is attempted.

To return to local-only operation, start Compose with just `compose.yaml`
and your previous local-model overlay. Provider selection is read when the
process starts; no runtime environment editing is needed.

## Verification

Unit tests disable real model requests. They cover native Gemini startup,
all three fallback pipelines, quota recovery, daily-budget exhaustion,
concurrency, deadlines and credential/provider errors. Existing tests remain
unchanged.

The opt-in overload tests are in `tests/test_busy_fallback.py` and
`tests/test_busy_retries.py`; quota-only
behavior remains the default when the overload setting is not enabled.
For fault injection with a real local model and isolated data, run
`deploy/vercel/check_resilience.sh` from the repository root. It replaces
only the e2e primary agents with a synthetic 503, leaves Gemma real, verifies
gzip plus conversation recovery, and deletes test records and the tmpfs stack.

From `ai-service/`:

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

For a **live Gemini evaluation**, after saving a valid key, run from
`ai-service/`. These use synthetic cases and never write application records.
They intentionally score the primary model directly, without fallback, so
quota failures cannot disguise Gemini failures as Gemma results.

```sh
AI_MODEL=google:gemini-3.5-flash-lite AI_LOCAL_INFERENCE=0 uv run --env-file ../.env python -m evals.run_evals reply --repeat 1 --max-concurrency 1 --case-interval 6 --check
AI_MODEL=google:gemini-3.5-flash-lite AI_LOCAL_INFERENCE=0 uv run --env-file ../.env python -m evals.run_evals assess --repeat 1 --max-concurrency 1 --case-interval 6 --check
AI_MODEL=google:gemini-3.5-flash-lite AI_LOCAL_INFERENCE=0 uv run --env-file ../.env python -m evals.run_evals feedback --repeat 1 --max-concurrency 1 --case-interval 6 --check
```

The report includes token/request counts, errors, p50/p95 latency including
failed runs, and the `LatestPointAddressed` lexical relevance signal. Review
actual replies as well: correct offers and shared words alone do not prove
human tone, sound assessment or useful coaching. A real speed or quality
improvement must be measured with the configured key; mocked tests cannot
establish it. API rate limits may require waiting between suites even at
concurrency 1. Direct evals do not use the HTTP service's daily-run cap.
`--case-interval` spaces case starts to reduce quota bursts; this waiting
time is excluded from the reported model latency. Evals use the same bounded
503 retry (one extra attempt outside overload mode) and never switch to Gemma.

Any browser or backend check that writes records must use `agora-e2e` with
its temporary database. Start the required baseline first:

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml up --build -d --wait
```

Then exercise the Gemini overlay with cloud budget zero to check real local
fallback without spending cloud quota; the dummy key is never sent because
Gemini is bypassed:

```sh
GOOGLE_API_KEY=test-only GEMINI_DAILY_REQUEST_LIMIT=0 docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.gemini.yaml up --build -d --wait
curl --fail http://localhost:8100/health
cd ai-service
uv run python -m evals.smoke_gemini_fallback
cd ..
GOOGLE_API_KEY=test-only docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.gemini.yaml down -v --remove-orphans
docker compose -p agora-e2e down -v
```

For a live Gemini browser check, keep the same isolated project and overlay
order, but use your actual private key and a positive cloud budget. Delete
records created during manual checks before stopping the stack. Never run
verification writes against ports 8000 / 8501 or the default backend volume.

The same backend smoke check can require the cloud primary:

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.gemini.yaml up --build -d --wait
cd ai-service
uv run python -m evals.smoke_gemini_fallback --primary
cd ..
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.gemini.yaml down -v --remove-orphans
docker compose -p agora-e2e down -v
```

`--primary` deliberately fails if quota exhaustion routes the check to Gemma,
so a successful fallback cannot be reported as a successful Gemini check.

## Verification status

Verified on 1 January 2027, for reducing unnecessary Gemma handoffs:

- All 443 AI-service tests and Ruff lint/format checks passed. The 400 existing
  tests were left unchanged; 43 new tests exercise cloud recovery, quota and
  usage limits, provider retry delays and the unchanged total deadlines.
- The same 18 injected short Groq HTTP incidents were run against an isolated
  copy of the original source and the revised source. Originally every case
  reached Gemma; with the revised Compose policy every case recovered on Groq.
  This is a controlled regression check, not a measured production failure rate.
- A real Gemini two-round conversation and feedback passed on the `agora-e2e`
  tmpfs stack: first reply 1.98 s, second round including assessment 2.70 s,
  feedback 1.93 s. Feedback identified Gemini. The test scenario and attempt
  were deleted.
- A separate process in the e2e AI container injected a primary quota error and
  one Groq 503, then required a real Groq response while forbidding any Gemma
  request. The assessment recovered on Groq in 1.05 s. It wrote no records.
- With the e2e cloud cap set to zero, the real Gemma fallback also completed
  two rounds and saved feedback: 27.87 s for the opening reply, 19.18 s for
  the second round including assessment, and 58.58 s for feedback. The test
  records were deleted and the e2e stack was removed with its volumes.
- The daily cloud cap remains 200 in the demo. Exhausting it intentionally
  selects Gemma until the next UTC day; this change does not remove provider
  quotas, raise the cap or establish a long-term availability improvement.
- Only the active `agora-demo` AI container was rebuilt and recreated. The
  backend, frontend and gateway retained their original container IDs and
  images. Read-only backend health verification reported Gemini available,
  and the new retry, timeout and cooldown settings were checked in the running
  AI container.

Repeat the recovery regression checks without spending cloud quota:

```sh
cd ai-service
uv run pytest -q tests/test_cloud_recovery.py
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

Verified on 28 December 2026:

- 271 AI-service tests passed, including the new Gemini routing and bounded
  503-retry tests; Ruff
  lint and formatting checks passed. Existing tests were not changed.
- 886 backend tests passed with an isolated test environment and in-memory
  databases; no backend source was changed.
- The merged Compose configuration preserved the private AI-service port,
  local model route, outbound cloud network and e2e tmpfs database.
- The zero-cloud-budget smoke check passed with real Gemma: opening reply
  19.41 s, second round including assessment 31.79 s, feedback 29.00 s.
  The logs measured assessment separately at about 3.88 s. These are one-run
  **local fallback** timings, not Gemini benchmarks. The created attempt and
  scenario were deleted, and the e2e stack was removed with its volumes.

The Google key was subsequently validated without displaying it. Initial live
checks observed provider 503s and a quota 429; the 429 exercised the real Gemma
handoff. After adding the bounded 503 retry, the live reply suite passed all
gated checks on 13 cases with no errors: p50 1.04 s, p95 4.09 s. The lexical
`LatestPointAddressed` score was 12/13. Exact verbatim `OfferQuoted` was 5/13
(informative: natural rephrasing can preserve the terms without matching the
exact string).

All three live suites subsequently passed their gated checks, using one run
per case, concurrency 1 and a 6-second interval between case starts:

| Suite | Cases | Run errors | p50 | p95 |
|---|---:|---:|---:|---:|
| Reply | 13 | 0 | 1.04 s | 4.09 s |
| Argument assessment | 37 | 0 | 0.72 s | 1.41 s |
| Coach feedback | 10 | 0 | 1.58 s | 8.18 s |

Assessment validity, injection-not-strong and repeat-not-strong were all 1.0.
Feedback covered every round and passed the number checks in every case.
Informative accuracy against the draft labels was 0.68 for argument strength,
0.73 for basis, and 0.89 for feedback tactics. Those scores are not perfect
semantic accuracy; the assessment labels are still marked unreviewed and need
human review before being treated as ground truth. Passing the rule gates
does not establish perfect negotiation judgment.

A primary-only e2e conversation also passed: opening reply 1.22 s, second round
including assessment 4.31 s, and feedback 1.34 s. The reply acknowledged the
release-check improvement and the coach grounded both round notes in the
player's messages. Feedback identified `google:gemini-3.5-flash-lite`; no
fallback was mistaken for a Gemini result. All synthetic records were deleted
and the isolated stack was removed.

These are small, one-run measurements, not a latency or quality guarantee.
Provider availability and account quotas can still cause errors or slower
local fallback. No billing settings were changed, and the key remains in the
ignored local `.env` file.

The regular `agora-mind` AI-service container was then switched to this
configuration. Only that container was recreated; the existing backend,
Streamlit frontend and React frontend continued running. Read-only verification
confirmed `/health` reports `google:gemini-3.5-flash-lite` as available, the
`agora-mind_backend-data` volume is preserved, no AI-service port is published,
and the Google key is absent from the backend and both frontend environments.

To check the active model without creating records:

```sh
curl --fail http://localhost:8000/health
```
