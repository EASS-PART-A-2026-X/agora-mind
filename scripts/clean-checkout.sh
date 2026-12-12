#!/usr/bin/env bash
# scripts/clean-checkout.sh: do what a grader does, on a fresh copy of the repo.
#
#   scripts/clean-checkout.sh                  the current commit (what graders get)
#   scripts/clean-checkout.sh --working-tree   the files as they are now, committed
#                                              or not (to check before committing)
#   CLONE_FROM=origin scripts/clean-checkout.sh   clone from GitHub instead
#
# The copy has no .env, and the stack runs as its own Compose project
# (agora-clean) on its own ports (backend 8200, frontend 8701). compose.yaml
# says `name: socratic-mind`, so a plain `docker compose up` in the copy would
# join the real project and its backend-data volume, and `down -v` would
# delete that data. Every compose command here passes `-p agora-clean`.
set -euo pipefail

PROJECT="agora-clean"
BACKEND_PORT=8200
FRONTEND_PORT=8701
mode="commit"
if [ "${1:-}" = "--working-tree" ]; then
  mode="working-tree"
elif [ -n "${1:-}" ]; then
  echo "usage: scripts/clean-checkout.sh [--working-tree]" >&2
  exit 2
fi

root="$(git rev-parse --show-toplevel)"
cd "$root"
sha="$(git rev-parse HEAD)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

if [ "$mode" = "commit" ]; then
  if [ -n "$(git status --porcelain)" ]; then
    echo "FAIL: uncommitted changes. The grader cannot see them; commit first,"
    echo "or run with --working-tree to test the files as they are."
    git status --short
    exit 1
  fi
  if [ "$sha" != "$(git rev-parse '@{u}' 2>/dev/null || true)" ]; then
    echo "WARNING: HEAD is not on GitHub yet (unpushed, or no upstream). Push it."
  fi
  source="$root"
  if [ "${CLONE_FROM:-}" = "origin" ]; then
    source="$(git remote get-url origin)" # what the grader clones
  fi
  git clone --quiet "$source" "$work" # committed files only: no .env, no .venv
  git -C "$work" checkout --quiet --detach "$sha" || {
    echo "FAIL: $sha is not in $source. Push it first."
    exit 1
  }
  label="$sha"
else
  # Tracked files plus new files that .gitignore doesn't exclude: what the next
  # commit would contain. .env and .venv are ignored, so they never come along.
  git ls-files -z --cached --others --exclude-standard |
    while IFS= read -r -d '' file; do
      [ -e "$file" ] || continue # deleted but not yet committed
      mkdir -p "$work/$(dirname "$file")"
      cp -p "$file" "$work/$file"
    done
  label="working tree on top of $sha"
fi

cd "$work"
if [ -e .env ]; then
  echo "FAIL: .env is committed. Rotate every key in it, then remove it."
  exit 1
fi

# Move the published ports, so this runs next to the normal and e2e stacks.
# `!override` replaces the port list; without it Compose would add these ports
# to 8000 and 8501 instead.
cat > compose.clean.yaml <<YAML
services:
  backend:
    ports: !override
      - "127.0.0.1:${BACKEND_PORT}:8000"
  frontend:
    ports: !override
      - "127.0.0.1:${FRONTEND_PORT}:8501"
YAML

compose() {
  docker compose -p "$PROJECT" --project-directory "$work" \
    -f compose.yaml -f compose.clean.yaml "$@"
}

# Refuse to touch anything but our own project before the first `up`.
resolved="$(compose config --format json | python3 -c 'import json, sys; print(json.load(sys.stdin)["name"])')"
if [ "$resolved" != "$PROJECT" ]; then
  echo "FAIL: the Compose project would be '$resolved', not '$PROJECT'. Stopping."
  exit 1
fi

cleanup() {
  status=$? # the exit status of the script, saved before anything else runs
  if [ "$status" -ne 0 ]; then
    echo "FAILED (exit $status). Last log lines from each service:"
    compose logs --tail 80 || true
  fi
  compose down -v --rmi local || true
  rm -rf "$work"
  if [ "$status" -eq 0 ]; then
    echo "Clean checkout OK: $label" # last, after the teardown output
  fi
}
trap cleanup EXIT # from here on, also remove containers, volume and images

compose up --build --wait --wait-timeout 180
check() { curl --fail --silent --show-error --output /dev/null "$@"; }
check "http://localhost:$BACKEND_PORT/health"
check "http://localhost:$FRONTEND_PORT/_stcore/health"
health="$(compose ps ai-service --format '{{.Health}}')"
if [ "$health" != "healthy" ]; then
  echo "FAIL: ai-service is '$health', not healthy."
  exit 1
fi
scripts/smoke-round.sh "http://localhost:$BACKEND_PORT"

for service in backend ai-service frontend; do
  (cd "$service" && uv sync --locked --quiet && uv run pytest --quiet)
done
