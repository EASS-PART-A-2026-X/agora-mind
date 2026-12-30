# React web frontend

The current public deployment uses a stable Vercel URL and the existing local
Gemini/Gemma server through a renewed API bridge. See the
[current Vercel runbook](vercel-local.md). The Vercel/Render instructions below
describe the earlier static-only Groq deployment; the current `vercel.json`
uses a server-side API function instead of the old Render rewrite.

The new UI lives in `frontend-web/` (React, Vite, TypeScript). The existing
`frontend/` remains the working Streamlit course version; neither Python
service is changed. All data and negotiation rules remain in the backend.

## Local use

Node 22.12+ and npm are required. Keep your existing local Gemma stack:

```sh
docker compose -f compose.yaml -f compose.model.yaml up --build -d --wait
npm --prefix frontend-web ci
npm --prefix frontend-web run dev
```

Open http://127.0.0.1:5173. Vite proxies `/api` to the existing backend at
`127.0.0.1:8000`. To use another *local* backend:

```sh
WEB_API_TARGET=http://127.0.0.1:8100 npm --prefix frontend-web run dev
```

This variable belongs to Vite's Node process, never the browser bundle. No
`VITE_` variables, model keys, database URLs or provider configuration are
needed in React. Do not use the normal local stack for test record creation.

Alternatively, add `-f compose.web.yaml` to the normal Compose command and
open http://localhost:8503. Streamlit stays at 8501. The React container serves
the production build with the same API gateway used at the public boundary.

## Free hosting on your own computer

For the local Gemma speed and persistent demo data, the existing protected
Cloudflare/localhost.run tunnel can serve React on your own computer. Set
`DEMO_REACT=1` and `DEMO_LOCAL_MODEL=1` in the private demo configuration,
then follow [React sharing steps](deployment-proposal.md#share-the-react-interface-from-this-computer).
It preserves per-login workspaces and password plus authenticator protection.
For explicit public entry without login, also set `DEMO_PUBLIC=1`; this uses
a separate, shared public database. See the
[public entry guide](deployment-proposal.md#public-entry-without-passwords-or-qr-codes).
The computer must stay awake and online. The separate Vercel/Render option
below works without the computer but has cold starts and disposable data.

## Free deployment: Vercel static UI + one Render container

```mermaid
flowchart LR
  Browser -->|HTTPS, static files| Vercel["Vercel Hobby: React dist"]
  Browser -->|same-origin /api| Vercel
  Vercel -->|HTTPS rewrite| Gateway["Render Free: API gateway"]
  Gateway -->|loopback HTTP| Backend["Existing FastAPI backend"]
  Backend --> DB[(Ephemeral SQLite)]
  Backend -->|loopback HTTP| AI["Existing AI service"]
  AI -->|HTTPS, server secret| Groq
```

Checked against provider documentation on 27 December 2026:

- [Vercel Hobby](https://vercel.com/docs/plans/hobby) is the free plan
  selected for this course demo. Limits include 100 GB fast data transfer and
  one million CDN requests; exhausted resources can pause service. This
  course demo uses a static Vite build, no Functions or database on Vercel.
- [Vercel limits](https://vercel.com/docs/limits) give external proxy requests
  a 120-second timeout and Hobby CLI source uploads a 100 MB limit.
  [External rewrites](https://vercel.com/docs/rewrites) keep `/api` same-origin.
  The UI waits up to 145 seconds for feedback to also support local Gemma;
  the unchanged cloud backend budget is about 91.5 seconds. The Vercel proxy
  can still end a request at 120 seconds. A Render cold
  start can exceed a request budget; the visitor must retry manually.
- [Render Free](https://render.com/docs/free) sleeps after 15 idle minutes,
  shares 750 instance hours per workspace/month, cannot attach a persistent
  disk, and loses local files on restart, redeploy and sleep. Free Postgres
  expires after 30 days, so it does not solve this demo's long-term storage.
  Keep the existing one-instance, disposable shared SQLite choice. Do not
  split backend and AI into two always-running Free instances.
- Render bandwidth/build overages can be billed when a payment method is
  present. Keep billing disabled / no payment method for this free-only demo
  and inspect account usage. No paid plan is needed or enabled by these files.
- [Groq quotas](https://console.groq.com/docs/rate-limits) depend on account
  and model. Keep the free account and the existing `groq:openai/gpt-oss-20b`.
  `AI_DAILY_REQUEST_LIMIT=100` counts agent runs, resets with the process,
  and does not guarantee provider quota. No Gemini or provider fallback.

### Exact manual deployment steps

No deployment, account change, commit or push was performed by this migration.
Review the diff, then commit/push yourself when ready. Vercel and Render
build the pushed revision, not the local working directory.

1. Sign in to Vercel with a **personal Hobby account**. Import the repository
   with Root Directory **frontend-web**, Framework **Vite**, Build Command
   **npm run build**, Output Directory **dist**, Install Command **npm ci**.
   Do not upgrade to Pro or create a paid team to import the organization repo.
   If the GitHub organization repository cannot be imported on your Hobby
   account, deploy a local static build with the CLI instead (below).
2. Note the exact stable production origin assigned by Vercel, for example
   `https://your-assigned-project.vercel.app`. Preview origins are not
   automatically trusted. Enter no provider secrets in Vercel.
3. In the existing Render Free service, change Dockerfile Path from
   `deploy/render/Dockerfile` to **deploy/web/Dockerfile**, repository root
   build context, health path **/healthz**, Docker Command blank. Keep
   compute **Free**. Keep `AI_MODEL=groq:openai/gpt-oss-20b`, private
   `GROQ_API_KEY`, `AI_DAILY_REQUEST_LIMIT=100`. Add
   `WEB_ALLOWED_ORIGINS=https://your-assigned-project.vercel.app` (exact
   scheme and host, no trailing slash). Render supplies `PORT`.
4. The Vercel `/api` rewrite in `frontend-web/vercel.json` targets
   `https://agora-mind.onrender.com/api/:path*`. If Render assigns another
   hostname, edit that destination before deploying Vercel. The old
   Streamlit Render image does **not** provide this `/api` gateway.
5. Deploy the reviewed revision on both services. Verify a read at
   `https://your-assigned-project.vercel.app/api/health`. Loading a page and
   reading health do not authenticate the Groq key. A separately authorized
   manual conversation is still needed to verify public Groq end-to-end.

For a personal Hobby CLI deployment when Git integration is unavailable:

```sh
cd frontend-web
npm ci
npm run build
npx vercel login
npx vercel                 # choose personal Hobby scope; no paid upgrades
# Inspect the preview, then publish only when ready:
npx vercel --prod
```

The tool prompts require your Vercel login. No CLI login or secret entry is
needed for local implementation/tests. Add the stable production origin to
Render before testing writes. Preview builds can display read-only data, but
writes from an unlisted origin are rejected. No wildcard origins.

### API boundary

Only `/api` routes from the documented backend contract are proxied. Both
Python services listen on loopback in Render. The gateway forwards content
type and the anonymous analytics ID only; no cookies, authorization headers,
provider secrets or arbitrary upstream addresses. Responses are `no-store`.
Writes require an exact allowed browser Origin, requests have a 400 KB cap,
writes share a 60/minute process cap, and at most two AI requests run at a time.
The gateway never retries writes, never decides negotiation outcomes and
never opens the database. Origin checks prevent cross-site browser writes;
they are not authentication. This is the explicitly shared public demo.

Vercel supplies HTTPS to the browser and forwards to Render over HTTPS;
its rewrite avoids a cross-origin browser API dependency. The gateway also
returns exact CORS headers for explicitly listed origins. There are no
credentials or sessions. CSP, nosniff and referrer-policy headers are set.
The gateway Python dependencies come from the existing locked backend project.

For rollback set Render's old Dockerfile and `/_stcore/health` path again;
Streamlit source, packaging and all its tests remain in place. The disposable
public database can reset on either deployment. There is no data migration.

## Verification (isolated data only)

```sh
npm --prefix frontend-web ci
npm --prefix frontend-web test
npm --prefix frontend-web run check
npm --prefix frontend-web run build
# Existing Python env with FastAPI, httpx and unittest, e.g. ai-service:
ai-service/.venv/bin/python -m unittest discover -s deploy/web -v
ai-service/.venv/bin/ruff check deploy/web
ai-service/.venv/bin/ruff format --check deploy/web
```

All browser tests require the Docker project label `agora-e2e` and a tmpfs
mount at backend `/app/data`; `e2e/guard.ts` checks these before opening a
page (including the profile read which can initialize a row). The URL is
fixed at localhost:8603. They never target the public site or private volume.
They create fictional scenarios, remove their attempts in reverse creation
order and delete scenarios and the test draft, even on test failure.

```sh
npm --prefix frontend-web exec -- playwright install chromium
# Run from repo root. Always execute down, including when a check fails.
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.web.yaml -f deploy/web/compose.e2e.yaml up --build -d --wait
npm --prefix frontend-web run test:e2e
(cd frontend && uv run pytest)
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.web.yaml -f deploy/web/compose.e2e.yaml down -v
```

`npm run test:e2e` includes a live **local Gemma** flow: two rounds,
assessment, fork, close, outcome, feedback and persisted history. Run it
from `frontend-web/` or use the prefix command above. It prints AI round and
feedback durations separately. The navigation check reports 18 warm screen
transitions (desktop and mobile), writes `frontend-web/test-results/navigation.json`
and screenshots. Its end marker is the visible destination heading, not a
completed API request. This isolates browser navigation from data and AI
waits; it is not equivalent to the older Streamlit full-page readiness metric.
It excludes public network latency, startup, Vercel deployment and Render
cold starts. See the evidence record below for actually observed results.

For CI without a local model, the browser job runs setup and desktop/mobile navigation flows. API unit tests explicitly simulate
failures; the complete local browser command also exercises failed sends. Live provider verification is separate.

## Evidence — 27 December 2026

Local checkout started clean on `main` at `bd973f0`; `git ls-remote` confirmed
that remote `main` matched. No commits or pushes were made.

- React production build passed; the JS bundle was about 407 KB / 127 KB gzip.
- **29 React unit tests** and **7 gateway tests** passed; the existing Streamlit suite
  passed **394 tests**, with no old test edits.
- Seven Chromium flows passed against the actual isolated backend and local
  Gemma: guided creation, draft leave protection, review pending edits, term
  removal/Undo, arguments, room edit, cancellation of deletion; real rounds,
  assessment, fork, both close outcomes, results, feedback after reload;
  failed sends, uncertain writes, offline navigation; desktop/mobile layout.
- In that run, two local Gemma round requests took **14.831 s** and
  **18.089 s**, and feedback took **29.908 s**. These include backend and
  model processing and local HTTP, not navigation.
- After the final mobile display refinement, six non-model flows passed again.
  The separate 18-transition navigation run had a **69.779 ms median**
  (range 31.199–135.932 ms) to the destination heading. Viewports 1440 and
  390 px; warm local Chromium; no matching Render resource limit for this
  browser/static-UI measurement. It is not directly comparable to the older
  1.854-second Streamlit complete-page measurement.
- Screenshots: [desktop](screenshots/react-home-desktop.png),
  [mobile](screenshots/react-home-mobile.png),
  [review](screenshots/react-review-desktop.png),
  [mobile practice](screenshots/react-practice-mobile.png). These use only bundled assets
  and the disposable stack.

Public Vercel deployment, external rewrite behavior on the actual account,
Render cold starts, real Groq key/model operation and public latency remain
unverified. The old public Streamlit demo was not used to create test data.


The separate Render API packaging rehearsal uses the same `agora-e2e`
project, its own tmpfs database, port 8604, 0.1 CPU and 512 MB. It uses local
Gemma and receives no Groq secret. Add this overlay to the test command:

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.web.yaml -f deploy/web/compose.e2e.yaml -f deploy/web/compose.render-e2e.yaml up --build -d --wait
python3 deploy/web/check_render.py
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.web.yaml -f deploy/web/compose.e2e.yaml -f deploy/web/compose.render-e2e.yaml down -v
```

The script refuses persistent data or mismatched resource limits and deletes
its fictional scenario and attempt in a `finally` block. Startup under the
small CPU quota can take several minutes (the image gives initial health
probes a ten-minute grace period and each child a bounded seven-minute
startup deadline); the React static site can still
render its navigation while the API wakes.

For a single command that installs/builds/tests React, starts the isolated
local-model stack, runs all browser flows and always tears it down:

```sh
./frontend-web/scripts/verify.sh
```

It refuses to start over an existing `agora-e2e` project. The optional Render
packaging rehearsal remains a separate command above. Streamlit and Python
gateway tests can be run independently with the listed commands.


The constrained Render API image rehearsal also passed health, scenario
creation, attempt creation, a real local Gemma call, close and outcome, then
deleted its scenario and attempt. That round took **43.298 seconds** through
the gateway with the backend and AI sharing 0.1 CPU / 512 MB. A sampled
container memory reading was 245.7 MiB (not a peak measurement). The local
model's output validation used the AI service's existing safe-reply path;
this is not evidence that every generated reply passed its validator.
The public Groq configuration was not called. The cold startup took several
minutes, distinct from both warm browser navigation and the round latency.


Cleanup completed: both isolated databases contained only seeded scenarios
and no test attempts before teardown. All `agora-e2e` containers, networks
and volumes were removed. The existing local projects and real data volume
were not used for verification. No commit, push or public deployment occurred.

## Visual correction against bd973f0 — 28 December 2026

The first React pass incorrectly reintroduced controls from an older AGENTS.md
UI description. The current interface follows the actual `frontend/` source
at `bd973f0`: a plain wordmark, no profile/name menu or appearance switch,
the compact marble cards and original example wording, a mobile navigation
popover, compact preparation, and the original conversation layout.
The extra footer, date inputs, expanded preparation settings and revealed-line
panel from the first port have been removed. Talking points and detailed
tracks use the existing collapsed presentation. Suggestions fill the reply
field for review before sending, as in the source interface.

`frontend-web/src/reference.css` maps the current Streamlit styles onto React's
DOM. The original Python services and `frontend/` remain unchanged. The new
`e2e/design-parity.spec.ts` checks the live reference and React side by side
at 1440 and 390 pixels, including header, wordmark, hero, title, Athena,
actions, heading and card bounds with less than one pixel tolerance. It also
checks the compact setup, room, real opening message and result hierarchy.
All three comparison tests passed; the 29 React unit tests, formatting and
production build passed after the correction.

Run the design-specific browser check on the existing isolated stack:

```sh
npm --prefix frontend-web run test:e2e -- design-parity.spec.ts
```

To reproduce the additional reference captures, run this afterwards (never
concurrently with another data-writing browser check because drafts are shared):

```sh
(cd frontend-web && node scripts/capture-reference.mjs)
(cd frontend-web && node scripts/capture-reference-pages.mjs)
```

Both capture helpers refuse a non-tmpfs/non-e2e stack. The page helper removes
its scenario, attempt and draft in `finally`. Screenshots go to the ignored
`frontend-web/test-results/design/` directory. Always finish with the complete
Compose `down -v` command above.

The earlier `flows.spec.ts` and `continuity.spec.ts` were not edited. They
still contain expectations for the initial port's UI (including date input,
review fields and always-visible phone navigation), so a passing full legacy
React browser suite is not claimed for this corrected design. Updating those
expectations requires review under the repository's rule against changing
existing tests to make them pass. The new comparison suite targets the
requested latest-commit interface directly.
