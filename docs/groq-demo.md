# Gemma locally, Groq in the demo

For the new React interface, use the [React web deployment guide](react-web.md).
It serves static files on Vercel and runs only the backend, AI service and API
gateway on Render. This runbook still describes the retained Streamlit option.

For the single-container free Render deployment, use the
[Render demo runbook](render-demo.md). The Compose overlay below is a
separate option for an existing Docker host.

`AI_MODEL` selects the provider at process startup. There is no browser toggle
and, with Groq as `AI_MODEL`, no automatic fallback between providers. (Groq can
also be the backup between Gemini and local Gemma: see
["Full chain"](gemini.md#full-chain-gemini--groq--local-gemma).) All three agents (reply,
assessment and feedback) use the selected model. Restart after changing it.

## What you need

1. Create a [Groq Console account](https://console.groq.com/).
2. Create an [API key](https://console.groq.com/keys).
3. Choose a text model available on your account's free plan. Check your
   account's [limits](https://console.groq.com/settings/limits) and the
   [supported models](https://console.groq.com/docs/models). Model availability
   and free quotas can change; this configuration does not enable paid billing.
4. Add `GROQ_API_KEY` as a secret on the hosting platform and set `GROQ_MODEL`
   to the model ID without the `groq:` prefix. Never commit or share the key.

On a host that runs the AI service directly rather than through Compose,
set `AI_MODEL=groq:<model-id>` and `GROQ_API_KEY` on that service. Set
`AI_LOCAL_INFERENCE=0` on the AI service, backend and frontend. `GROQ_MODEL`
is an input to the Compose overlay only; it does not configure the app by itself.

The demo sends negotiation messages and coach-review context to Groq.
Use fictional scenarios. A different model can rate or phrase things
differently, so run the model evaluations before relying on its behavior.

## Local run (unchanged)

From the repository root, use your existing command:

```sh
docker compose -f compose.yaml -f compose.model.yaml up --build -d --wait
```

This still runs `ollama:ai/gemma3-qat:4B`. Groq credentials are not required.
If you normally use `compose.native-ollama.yaml`, keep using that instead.

## Demo configuration

Use `deploy/compose.groq.yaml` instead of either local-model overlay. It reads
only the explicitly supplied Groq settings, enables outbound access for the
AI service, and sets the cloud timeouts in all three services. Missing or
empty model/key settings stop Compose before starting containers.

For the protected demo, the Compose file order is:

```sh
docker compose -p agora-demo --env-file deploy/.env.demo \
  -f compose.yaml -f deploy/compose.prod.yaml -f deploy/compose.groq.yaml \
  up --build -d --wait
```

Supply `GROQ_API_KEY` and `GROQ_MODEL` privately in the process environment.
Keep `DEMO_LOCAL_MODEL` disabled. The current `deploy/demo` helper does not
add the Groq overlay, so do not use `deploy/demo up` to start this variant.
This command assumes the existing protected-demo credentials and factor
files have already been initialized; see [that runbook](deployment-proposal.md).
It preserves the existing access controls and demo database. Use a separate
host for the public demo. Creating a hosting account, provisioning storage,
and publishing a URL are separate steps: this overlay alone does not deploy
to Render or publish a website.

The app caps agent runs at 200 per UTC day per AI-service process by default
(`GROQ_DAILY_REQUEST_LIMIT` overrides it). A round can use several runs and
provider requests. This cap resets on restart and does not guarantee remaining
provider quota or prevent charges on an account with paid billing enabled.
Provider failures keep the existing error handling; they do not switch to Gemma.

## Verify without a key or live model calls

```sh
cd ai-service
uv sync --locked
AI_MODEL= AI_LOCAL_INFERENCE=0 uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Tests disable real model requests. Live Groq behavior and end-to-end deployment
remain unverified until an account, a model and a private API key are configured.
Any tests that write records must use the disposable `agora-e2e` stack from
`AGENTS.md`; never use the demo or your local application's database for tests.
