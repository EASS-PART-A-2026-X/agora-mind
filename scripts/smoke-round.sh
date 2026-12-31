#!/usr/bin/env bash
# scripts/smoke-round.sh <backend URL>: start a try on the first scenario, send
# one round, and check that the AI service wrote the reply (reply_source "ai").
# Only for throwaway stacks (CI, clean checkout, e2e): it writes a try and a
# round, then deletes the try it made.
set -euo pipefail
base="${1:?usage: scripts/smoke-round.sh http://localhost:8100}"

test_stack() {
  docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f "${E2E_MODEL:-compose.model.yaml}" "$@"
}
[ "$base" = "http://localhost:8100" ] || {
  echo "Refusing to create a try outside the isolated e2e stack." >&2
  exit 1
}
[ "$(test_stack port backend 8000)" = "127.0.0.1:8100" ]
[ "$(test_stack exec -T backend stat -f -c %T /app/data)" = tmpfs ]
base=http://127.0.0.1:8100

json() { python3 -c "import json, sys; print(json.load(sys.stdin)$1)"; }
scenario="$(curl --fail --silent --show-error "$base/scenarios?limit=1" | json '[0]["id"]')"
attempt="$(curl --fail --silent --show-error -X POST "$base/scenarios/$scenario/attempts" | json '["id"]')"
cleanup() { curl --fail --silent --show-error -X DELETE "$base/attempts/$attempt" >/dev/null; }
trap cleanup EXIT
source="$(curl --fail --silent --show-error -X POST "$base/attempts/$attempt/rounds" \
  -H "Content-Type: application/json" \
  -d '{"user_message": "Hello, thanks for meeting me."}' | json '["reply_source"]')"
if [ "$source" != "ai" ]; then
  echo "FAIL: the round's reply_source is '$source', not 'ai'."
  exit 1
fi
echo "Smoke round OK: reply_source ai"
