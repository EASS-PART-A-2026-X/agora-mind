#!/usr/bin/env bash
# Check real service failure and recovery on the already-running throwaway stack.
set -euo pipefail
cd "$(dirname "$0")/.."
test_stack() {
  docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml -f "${E2E_MODEL:-compose.model.yaml}" "$@"
}
base=http://127.0.0.1:8100
[ "$(test_stack port backend 8000)" = "127.0.0.1:8100" ] || exit 1
[ "$(test_stack exec -T backend stat -f -c %T /app/data)" = tmpfs ] || exit 1
sid=$(curl -fsS "$base/scenarios?limit=1" | python3 -c 'import json,sys;print(json.load(sys.stdin)[0]["id"])')
aid=$(curl -fsS -X POST "$base/scenarios/$sid/attempts" | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
cleanup() {
  test_stack start --wait ai-service
  curl -fsS -X DELETE "$base/attempts/$aid"
}
trap cleanup EXIT
round_source() {
  curl -fsS "$base/attempts/$aid/rounds" -H 'Content-Type: application/json' \
    -d '{"user_message":"Could you explain your offer?"}' |
    python3 -c 'import json,sys;print(json.load(sys.stdin)["reply_source"])'
}
rounds_used() {
  curl -fsS "$base/attempts/$aid" | python3 -c 'import json,sys;print(json.load(sys.stdin)["rounds_used"])'
}
[ "$(round_source)" = ai ]
test_stack stop ai-service
# No negotiation without the AI service: a 503, and the try keeps its 1 round.
refused=$(curl -sS -w '\n%{http_code}' "$base/attempts/$aid/rounds" -H 'Content-Type: application/json' \
  -d '{"user_message":"Could you explain your offer?"}')
[ "$(printf '%s' "$refused" | tail -n 1)" = 503 ]
[ "$(printf '%s' "$refused" | head -n 1)" = '{"detail":"AI service unavailable"}' ]
[ "$(rounds_used)" = 1 ]
curl -fsS "$base/scenarios/$sid" >/dev/null
test_stack start --wait ai-service
[ "$(round_source)" = ai ]
[ "$(rounds_used)" = 2 ]
# Close never needs the AI service; feedback does.
test_stack stop ai-service
curl -fsS "$base/attempts/$aid/close" -H 'Content-Type: application/json' -d '{"outcome":"NO_DEAL"}' >/dev/null
[ "$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$base/attempts/$aid/feedback")" = 503 ]
test_stack start --wait ai-service
[ "$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$base/attempts/$aid/feedback")" = 201 ]
curl -fsS "$base/attempts/$aid/feedback" | python3 -c 'import json,sys;assert len(json.load(sys.stdin)["rounds"]) == 2'
echo "AI service down: round 503 with nothing written, close works, feedback 503; back up: AI round, feedback saved."
