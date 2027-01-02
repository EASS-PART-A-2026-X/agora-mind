# Agora Mind AI service

The third service. It writes the counterpart's words for each practice round
(`POST /reply`) and the coach feedback on a closed try (`POST /feedback`). Only the
backend calls it; it stores nothing. The backend decides every offer and keeps
the hidden limits, so they never reach a model. The full contract is in the
repository's `CLAUDE.md` ("AI service contract").

## Run

```bash
cd ai-service
uv sync
uv run fastapi dev --port 8001     # http://localhost:8001/docs
```

With `AI_MODEL` unset, empty or `offline`, no model is configured:
`/reply`, `/assess` and `/feedback` answer 503 `"AI model is not
configured"`, and `/health` reports `model_configured: false`. Online-only:
there is no offline model any more. To run a real model, put the settings in
the git-ignored `.env` at the repository root and pass it in:

```bash
# ../.env
AI_MODEL=google:<model-id>
GOOGLE_API_KEY=...

uv run --env-file ../.env fastapi dev --port 8001
```

Other providers follow the same pattern (`ollama:<tag>` with
`OLLAMA_BASE_URL=http://localhost:11434/v1`, `openai:<model-id>` with
`OPENAI_API_KEY`, `anthropic:<model-id>` with `ANTHROPIC_API_KEY`).
`AI_DAILY_REQUEST_LIMIT` (optional) caps the agent runs per UTC day.

For Groq use `AI_MODEL=groq:<model-id>` and `GROQ_API_KEY`. All three agents
(reply, assessment and feedback) use that provider. Settings are read at
process startup: restart the service after changing them. The model ID must
be available to your Groq account; free-tier quotas depend on the model.

The local command with `compose.model.yaml` still selects Gemma. The separate
`deploy/compose.groq.yaml` overlay selects Groq for a demo without editing
the local model configuration. See [the Groq demo guide](../docs/groq-demo.md).

For Gemini Flash-Lite with automatic local Gemma fallback on quota exhaustion,
add `compose.gemini.yaml` **after** your local-model overlay. All three agents
use native JSON on Gemini; quota routing uses request-local model contexts.
Set `AI_FALLBACK_ON_OVERLOAD=1` to hand Google 503s to local Gemma too, with
a separate cooldown before returning to Gemini. The demo enables this mode
with `AI_BUSY_RETRIES=2`: up to three Gemini attempts before the handoff,
all within the existing cloud deadline.
Setting `AI_BACKUP_MODEL=groq:<model-id>` turns on the full chain, Gemini →
Groq → local Gemma, for every temporary failure, with one time budget per
request. See ["Full chain"](../docs/gemini.md#full-chain-gemini--groq--local-gemma).
The Gemini Compose overlay gives short Groq HTTP failures one bounded retry
before using Gemma, and separates Groq's short temporary-failure cooldown from
its quota pause. It also passes the cloud timeouts from your private environment
file; the total request deadlines and daily cloud cap stay unchanged.
See [the Gemini setup and verification guide](../docs/gemini.md) for private
key setup, deadlines, quality checks and measured-latency evaluations.

## Test

```bash
uv run pytest                                   # no key, no network
uv run ruff check . && uv run ruff format --check .
```

Evals (Lecture 9): `uv run python -m evals.run_evals reply` (or `feedback`);
they score a real model only — without `AI_MODEL` the runner refuses (exit 2).
See "Evaluation results" in the repository's README.

The tests never call a real model: `tests/conftest.py` sets
`models.ALLOW_MODEL_REQUESTS = False`, and each test swaps in a `TestModel` or a
scripted `FunctionModel` with `agent.override(...)`.

## Files

| File | What it holds |
|---|---|
| `app/schemas.py` | the request and response models |
| `app/numbers.py` | `numbers_in()`: which numbers a text mentions |
| `app/rules.py` | the text rules (forbidden words, sentences, the final line), shared by validators and evals |
| `app/assess_agent.py` | the `/assess` agent, its prompt (which judges substance generically, not keywords) and its output validator |
| `app/reply_agent.py` | the `/reply` agent, its prompt and its output validator |
| `app/feedback_agent.py` | the `/feedback` agent, its prompt and its output validator |
| `app/main.py` | the endpoints, the daily cap and the error mapping |
| `app/model_routing.py` | request-local provider selection, cooldowns, time budget and what moves to the next provider |
| `app/local_agents.py` | the backup providers' agents: Groq's, and Gemma's local pipelines |
| `evals/` | the eval cases (`*_cases.yaml`) and `run_evals.py` |
