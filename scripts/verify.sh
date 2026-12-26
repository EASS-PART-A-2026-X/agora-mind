#!/usr/bin/env bash
# Reproduce the release checks with no model key, analytics or real user data.
set -euo pipefail
cd "$(dirname "$0")/.."
export AI_MODEL="" AI_SERVICE_URL="" POSTHOG_API_KEY="" AI_DAILY_REQUEST_LIMIT=""
export PYDANTIC_AI_NO_BANNER=1
python3 deploy/check_config.py
python3 -m unittest discover -s scripts
for service in backend ai-service frontend; do
  (
    cd "$service"
    uv sync --locked
    uv run --locked ruff check .
    uv run --locked ruff format --check .
    uv run --locked pytest -q
  )
done
(
  cd ai-service
  # Evals score a real model: without AI_MODEL the runner refuses (exit 2).
  if uv run --locked python -m evals.run_evals reply; then
    echo "Evals ran without a model: expected a refusal." >&2
    exit 1
  fi
)
(cd frontend && uv run --locked playwright install chromium)
active="$(docker compose -p agora-e2e ps -aq)"
if [ -n "$active" ]; then
  echo "The isolated project is already in use. Finish that session first." >&2
  exit 1
fi
trap 'docker compose -p agora-e2e down -v' EXIT
docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f compose.model.yaml up --build -d --wait
curl -fsS http://127.0.0.1:8100/health
curl -fsS http://127.0.0.1:8601/_stcore/health
echo
scripts/smoke-round.sh http://localhost:8100
scripts/check-recovery.sh
(cd frontend && uv run --locked pytest e2e --base-url http://localhost:8601 -q)
