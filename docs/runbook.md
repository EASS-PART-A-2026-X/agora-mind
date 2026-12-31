# Runbook

Operating details behind the [README](../README.md): model options, failure
handling, timeouts, data and troubleshooting. Run every command from the
repository root unless a step says otherwise.

## Choose a model

The app needs a model to negotiate. Without one it starts, but it is read-only.

| Option | Needs | Compose files after `compose.yaml` |
|---|---|---|
| Local Gemma (default) | Docker Model Runner, no account or key | `compose.model.yaml` |
| Gemini, with local Gemma as fallback | `GOOGLE_API_KEY` in `.env` | `compose.model.yaml`, then `compose.gemini.yaml` |
| Native Ollama on a Mac | [Ollama](https://ollama.com/download), `ollama pull gemma3:4b` | `compose.native-ollama.yaml` (instead of `compose.model.yaml`) |

Prepare the default once:

```sh
docker desktop enable model-runner
docker model pull ai/gemma3-qat:4B
```

Check which model is in use:

```sh
curl http://localhost:8000/health
```

Gemini setup, the optional Groq step and the fallback rules are in
[gemini.md](gemini.md).

### Speed on a Mac

If replies are slow, try native Ollama, which uses the Mac's GPU directly.
Keep the 4B model on an 8 GB machine. A smaller model writes weaker replies and
fails validation more often. To avoid a slow first reply after a pause, start
Ollama with `OLLAMA_KEEP_ALIVE=30m ollama serve`. Feedback is the slowest call,
because the coach re-reads the whole conversation.

Replies are not streamed: each one is validated in full before it is saved or
shown.

## Run without Docker

Start each service in its own terminal. Set `AI_MODEL` and its key in `.env`
first (see [`.env.example`](../.env.example)).

```sh
cd ai-service && uv run --env-file ../.env fastapi dev --port 8001
cd backend && AI_SERVICE_URL=http://localhost:8001 uv run uvicorn app.main:app --reload
cd frontend && uv run streamlit run streamlit_app.py
npm --prefix frontend-web ci && npm --prefix frontend-web run dev   # http://127.0.0.1:5173
```

With a local model, also set `AI_LOCAL_INFERENCE=1` for all three Python
services so that they wait long enough for it.

## What happens when something fails

A failed AI call never writes half a round. The backend saves the message,
reply and offers together, or nothing.

| Failure | Backend answer | Effect |
|---|---|---|
| AI service stopped or unreachable | 503 | Message not sent, text kept for resending |
| Model too slow | 503 | Same |
| Daily request cap reached, with no local fallback | 503 | Same |
| Wrong key or provider error | 503 | Same |
| Reply still breaks the rules after the agent's retries | 201 | The round is saved with a fixed, safe sentence that states the backend's offer |
| Rating still breaks the rules after the agent's retries | 201 | The argument counts as `WEAK`, so the offer stays |
| Message unrelated to the negotiation | 422 | The user is asked to rephrase, and no round is used |
| Coach review breaks the rules | 502 | Nothing stored, the user can ask again |
| Backend stopped | none | The page says the server can't be reached |

Closing a try, its outcome, scenarios and saved feedback never need the AI
service.

Retries: the backend retries `/assess` and `/reply` once, and only when the
connection itself failed. The frontends never resend a message on their own.

## Timeouts

Each layer waits longer than the one inside it. From round 2, a round makes two
AI calls in sequence: `/assess`, then `/reply`.

| Layer | `/assess` | `/reply` | `/feedback` |
|---|---:|---:|---:|
| AI service, cloud model only | 5 s | 8 s | 25 s |
| Backend read timeout, cloud model only | 7 s | 10 s | 30 s |
| AI service, with a local model | 30 s | 45 s | 120 s |
| Backend read timeout, with a local model | 33 s | 48 s | 125 s |

The local values apply when `AI_LOCAL_INFERENCE=1`, which all three model
overlays set. With the Gemini overlay, Gemini itself gets 10, 12 and 25 seconds
inside those totals. The Streamlit page waits 40 seconds for a round and 100 for
feedback, or 105 and 140 with a local model.

## Failure drill

Use the isolated `agora-e2e` stack, never your own data. It has its own ports
and an in-memory database.

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml up --build -d --wait
scripts/check-recovery.sh
docker compose -p agora-e2e down -v
```

The script plays a round, stops the AI service, checks that the next round is a
503 and that nothing was saved, starts the service again and finishes the try.

To see it in the browser, open http://localhost:8601, start a try and send a
message. Then run `docker compose -p agora-e2e stop ai-service` and send
another. The page reports that the message was not sent and keeps the text.
After `docker compose -p agora-e2e start ai-service`, **Send again** works.

### Persistence check

On 26 November 2026, at commit `e479856`, the backend container was replaced
while its named volume was kept. The container ID changed, and the scenario's
API response was the same before and after. To repeat it on your own
installation, which changes no records:

```sh
curl -s http://localhost:8000/scenarios > before.json
docker compose -f compose.yaml -f compose.model.yaml up -d --force-recreate --no-deps --wait backend
curl -s http://localhost:8000/scenarios | diff before.json - && echo "Data kept"
rm before.json
```

## Restart, reset, back up, restore, roll back

`C` below stands for `docker compose -f compose.yaml -f compose.model.yaml`.

| Action | Effect on data | Command |
|---|---|---|
| Restart | None | `C restart` |
| Stop | None, the volume stays | `C down` |
| Reset | **Deletes every negotiation**, then adds the examples | `C down -v`, then `C up -d --wait` |
| Back up | Copies the database while the app runs | `scripts/backup-db.sh` |
| Restore | Replaces the database, asks first | `scripts/backup-db.sh --restore backups/app-<time>.db` |
| Roll back | Runs older code on the same data. Restore the matching backup too if you need the old data | `git checkout <tag>`, then `C up --build -d --wait` |

Backup and restore were last exercised on 4 December 2026, on a temporary
volume.

### Data from before the rename

The project was called `socratic-mind` until December 2026, and its old volume
is not picked up automatically. To keep that data, copy it once before the first
start under the new name:

```sh
docker volume create agora-mind_backend-data
docker run --rm -v socratic-mind_backend-data:/from -v agora-mind_backend-data:/to alpine sh -c 'cp -a /from/. /to/'
```

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| "Live practice is paused" | No model is running | Start with a model overlay (see [Choose a model](#choose-a-model)), then reload |
| "Your message was not sent" | The AI service is down, slow or out of budget | `docker compose logs ai-service`, then send again. Logs never hold user text |
| Logs say "AI model misconfigured" | Missing or wrong key for the provider in `AI_MODEL` | Correct `.env` and restart |
| Replies stop after many rounds | `AI_DAILY_REQUEST_LIMIT` reached | Wait for 00:00 UTC, or restart the AI service |
| A port is already in use | Another stack is running | `docker compose ls`, then stop it |
| The browser tests refuse to run | They accept only the isolated stack | Use `--base-url http://localhost:8601` |

## Re-record the walkthrough video

The recorder needs Node dependencies, Playwright Chromium and `ffmpeg`. It
deletes the records it creates.

```sh
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml -f compose.web.yaml -f deploy/web/compose.e2e.yaml up --build -d --wait
(cd frontend-web && node scripts/record-walkthrough.mjs)
docker compose -p agora-e2e down -v
```
