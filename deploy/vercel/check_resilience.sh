#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
if [ -n "$(docker ps -aq --filter label=com.docker.compose.project=agora-e2e)" ]; then
    echo "Stop the existing agora-e2e stack before this rehearsal."
    exit 1
fi
export COMPOSE_PROFILES=""
export DEMO_PASSWORD_HASH=unused-test-placeholder
export DEMO_EXTRA_LOGINS=""
export DEMO_HOST=""
export DEMO_POSTHOG_API_KEY=""
export DEMO_POSTHOG_HOST=""
compose() {
    docker compose -p agora-e2e --env-file /dev/null \
        -f compose.yaml -f deploy/compose.prod.yaml -f compose.model.yaml \
        -f deploy/compose.react.yaml -f deploy/compose.public.yaml \
        -f compose.e2e.yaml -f deploy/public/compose.e2e.yaml \
        -f deploy/vercel/compose.busy-e2e.yaml "$@"
}
trap 'compose down -v --remove-orphans' EXIT
compose up --build -d --wait
python3 deploy/vercel/check_compression.py
node deploy/vercel/check_e2e.mjs
python3 deploy/vercel/check_busy_attempts.py
python3 deploy/vercel/check_compression.py --overload
npm --prefix frontend-web run test:e2e -- e2e/recovery.spec.ts
