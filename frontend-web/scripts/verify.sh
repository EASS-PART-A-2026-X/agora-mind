#!/bin/sh
# Always destroy only this run's isolated test stack, including after failure.
set -eu
cd "$(dirname "$0")/../.."
if [ -n "$(docker ps -aq --filter label=com.docker.compose.project=agora-e2e)" ]; then
  echo 'An agora-e2e project already exists. Finish that run before verification.' >&2
  exit 1
fi
npm --prefix frontend-web ci
npm --prefix frontend-web test
npm --prefix frontend-web run check
npm --prefix frontend-web run build
npm --prefix frontend-web exec -- playwright install chromium
compose() {
  docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml \
    -f compose.model.yaml -f compose.web.yaml -f deploy/web/compose.e2e.yaml "$@"
}
cleanup() { compose down -v; }
trap cleanup EXIT
trap 'exit 130' INT TERM
compose up --build -d --wait
npm --prefix frontend-web run test:e2e
