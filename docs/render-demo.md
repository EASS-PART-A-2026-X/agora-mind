# Render Free live demo

For the new React interface, use the [React web deployment guide](react-web.md).
It serves static files on Vercel and runs only the backend, AI service and API
gateway on Render. This runbook still describes the retained Streamlit option.

This deployment runs the existing Streamlit frontend, backend and AI service
as three HTTP processes inside one Render Free Docker container. Only the
frontend listens publicly; both APIs listen on loopback. It uses the same
application code and each service's locked dependencies. The local Gemma
Compose commands are unchanged.

The demo has one shared workspace, visible and editable by everyone who has
the link. Use fictional data only. Its SQLite database is created in the
container, never uploaded from your computer. Data can disappear when Render
restarts, sleeps or redeploys. This disposable-data behavior was chosen for
the course demo. It has no account isolation; the separate protected-demo
runbook remains available for private use.

## Publish the source first

Review the local diff, then commit and push the changes yourself to the branch
selected in Render. Do not include `.env` files, API keys or local databases.
Render builds the GitHub revision, not your local working directory.

## Render creation form

Select only `EASS-PART-A-2026-X/agora-mind` and enter:

| Field | Value |
| --- | --- |
| Name | `agora-mind` (or another available name) |
| Language | Docker |
| Branch | The branch containing the reviewed deployment files, normally `main` |
| Region | Keep your selected region |
| Root Directory | Leave empty |
| Dockerfile Path | `deploy/render/Dockerfile` |
| Compute | **Free — $0/month** |
| Advanced: Docker Build Context Directory | Repository root (`.`), if shown |
| Advanced: Health Check Path | `/_stcore/health` |
| Advanced: Docker Command | Leave empty |

Under Environment Variables add:

| Key | Value |
| --- | --- |
| `AI_MODEL` | `groq:openai/gpt-oss-20b` |
| `GROQ_API_KEY` | Your private Groq key, entered only in Render |
| `AI_DAILY_REQUEST_LIMIT` | `100` |

The example model is listed in Groq's supported models and free-plan limits.
Confirm availability on your own account's Limits page before deployment.
GPT-OSS gets low reasoning effort and a 2,048-token completion budget for
each agent; its reasoning shares that budget with the structured answer.
Other providers, including local Gemma, keep their existing settings.

Do not paste your local `.env` into Render. In particular, no local database
URL, `BACKEND_URL`, `AI_SERVICE_URL` or Ollama address is needed. The launcher
sets internal URLs, disables analytics, and gives the Groq key only to the AI
process. Render supplies the public `PORT` and hostname. The image excludes
local data, keys, tests and virtual environments from its build context.

After the source is on GitHub and these fields are set, select **Deploy web
service**. Wait for the build and for `All three demo services ready.` in the
logs. Open the HTTPS URL Render actually assigns; do not guess the hostname.
Startup verifies configuration and process health, but does not authenticate
the Groq key or make a paid/free provider request. A successful live AI run
must still be verified separately.

If startup says `Set GROQ_API_KEY`, add the missing secret under Environment
and redeploy. A stopped child process stops the whole container, allowing
Render to restart the service instead of leaving a working-looking frontend
with a dead backend. SIGTERM is forwarded to all three processes.

## Limits

- Render Free sleeps after 15 minutes without traffic. The first visit after
  sleep includes platform spin-up and application startup; starting these
  Python services under a strict 0.1 CPU quota can take several minutes.
  The workspace shares 750 free instance hours each month. This deployment
  uses one instance.
- Groq has per-minute and per-day request and token quotas. A round after
  round one calls both assessment and reply, and validators may retry. The
  app's daily cap counts agent runs, not provider requests, and resets on
  restart. It is not a billing guarantee. Keep the Groq account on its free
  plan if no charges are authorized.
- Public visitors share this app's quota. The existing frontend demo write
  throttles apply, but there is no public login or per-user history.
- The 512 MB memory budget is for a small class demo; concurrent visitors can
  exhaust it. The packaging check also limits the container to 0.1 CPU, but
  does not establish production capacity or measure the live Render host.

The frontend reuses one HTTP client across page reruns, keeping analytics
headers and timeouts per request. Navigation callbacks update the destination
before the page reads data, avoiding a second render of the old screen.
My negotiations groups one paginated read of attempts instead of requesting
each scenario's attempts separately. Backend records are not cached. The image
precompiles Python dependencies and application code during the build to
reduce startup compilation work on the small CPU allocation. Docker health
probes use lightweight curl requests instead of starting another Python
interpreter each time, with a four-minute startup grace period. The launcher
still stops the container if a child process exits.

References: [Render Docker](https://render.com/docs/docker),
[Render Free limits](https://render.com/docs/free),
[Render environment variables](https://render.com/docs/configure-environment-variables),
[Groq model](https://console.groq.com/docs/model/openai/gpt-oss-20b),
[Groq limits](https://console.groq.com/docs/rate-limits).

## Verify locally with no Groq key

Run from the repository root. The extra service `render-demo` is part of the
same disposable `agora-e2e` project and has its own tmpfs database and port
8602. It uses the existing local model to verify the packaging and flow.
Never run the record-creating check against a live demo or private database.

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f deploy/render/compose.e2e.yaml up --build -d --wait
python3 deploy/render/check_e2e.py
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f deploy/render/compose.e2e.yaml down -v
```

The check creates a fictional scenario and attempts, exercises rounds,
assessment, forking, close, outcome and AI feedback, and deletes its records
in a `finally` block. Always run `down -v` even if a check fails.

To measure navigation after starting the stack, before `down -v`, run:

```sh
frontend/.venv/bin/python deploy/render/benchmark_navigation.py
```

This requires the frontend development environment and Playwright Chromium
(`cd frontend && uv sync --locked && uv run playwright install chromium`).
It refuses to run unless the Render image uses its e2e port and tmpfs database.
It clicks Home, My negotiations and How it works three times and reports
individual durations and a median. It creates no negotiations or AI calls;
opening the app can initialize the default profile only in that throwaway DB.
The measurement excludes initial startup, Render cold starts and public
network latency. Compare runs with the same resources, data and screens.

On 27 December 2026, a local reproduction with 0.1 CPU, 512 MB, the ten seed
scenarios and no practice attempts measured a median of 6.210 seconds before
the navigation/HTTP changes and 1.854 seconds afterwards, across nine
navigation actions per run. These are warm local browser measurements, not
a guarantee of live Render latency or AI response speed.

Additional code checks:

```sh
(cd ai-service && AI_MODEL= AI_LOCAL_INFERENCE=0 uv run --locked pytest -q && uv run --locked ruff check . && uv run --locked ruff format --check .)
ai-service/.venv/bin/ruff check deploy/render
ai-service/.venv/bin/ruff format --check deploy/render
git diff --check
```
