#!/usr/bin/env bash
# scripts/clean-checkout.sh: do what a grader does, on a fresh copy of the repo.
#
#   scripts/clean-checkout.sh                  the current commit (what graders get)
#   scripts/clean-checkout.sh --working-tree   the files as they are now, committed
#                                              or not (to check before committing)
#   CLONE_FROM=origin scripts/clean-checkout.sh   clone from GitHub instead
#
# Run the same verification as the workspace, in a checkout with no .env.
# scripts/verify.sh owns the temporary agora-e2e project and its teardown.
set -euo pipefail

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
for private in .env deploy/.env.demo deploy/.env.password; do
  if [ -e "$private" ]; then
    echo "FAIL: $private is committed. Rotate the credentials and remove it."
    exit 1
  fi
done

docker compose config --quiet
scripts/verify.sh
echo "Clean checkout OK: $label"
