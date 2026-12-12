#!/usr/bin/env bash
# scripts/backup-db.sh: copy the backend's SQLite database out of its volume,
# or put a copy back.
#
#   scripts/backup-db.sh                    backups/app-<UTC time>.db
#   scripts/backup-db.sh --restore FILE     replace the database with FILE
#
# It uses Python's sqlite3 backup API inside the backend container, so a copy
# taken while the app runs is still consistent (a plain file copy could catch
# a half-written page). The backend must be running.
#
# Which stack: the default project (compose.yaml, `socratic-mind`). For another
# one set COMPOSE, for example the e2e stack:
#   COMPOSE="docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml" \
#     scripts/backup-db.sh
set -euo pipefail

COMPOSE="${COMPOSE:-docker compose}"
DB=/app/data/app.db
TMP=/tmp/agora-backup.db # inside the container (not on the volume)

root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
cd "$root"
compose() { $COMPOSE "$@"; }

if [ -z "$(compose ps -q backend)" ]; then
  echo "FAIL: the backend is not running. Start it first: $COMPOSE up -d backend"
  exit 1
fi

if [ "${1:-}" = "" ]; then
  mkdir -p backups
  out="backups/app-$(date -u +%Y%m%dT%H%M%SZ).db"
  compose exec -T backend python -c "
import sqlite3
src = sqlite3.connect('$DB')
dst = sqlite3.connect('$TMP')
src.backup(dst)
dst.close()
src.close()
"
  compose cp "backend:$TMP" "$out"
  compose exec -T backend rm -f "$TMP"
  python3 - "$out" <<'PY'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
ok = db.execute("PRAGMA integrity_check").fetchone()[0]
count = db.execute("SELECT COUNT(*) FROM scenarios").fetchone()[0]
print(f"Backup OK: {sys.argv[1]} (integrity {ok}, {count} negotiations)")
PY
elif [ "${1:-}" = "--restore" ] && [ -n "${2:-}" ]; then
  file="$2"
  [ -f "$file" ] || { echo "FAIL: no such file: $file"; exit 1; }
  python3 - "$file" <<'PY'
import sqlite3, sys
db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
    sys.exit(f"FAIL: {sys.argv[1]} is not a healthy SQLite database")
PY
  read -r -p "Replace the database of '$COMPOSE' with $file? Type yes: " answer
  [ "$answer" = "yes" ] || { echo "Nothing changed."; exit 1; }
  compose stop frontend # no writes from the page while the copy goes in
  compose cp "$file" "backend:$TMP"
  # Written through the backup API into the existing file, so the file keeps
  # its owner (the backend's non-root user).
  compose exec -T backend python -c "
import sqlite3
src = sqlite3.connect('$TMP')
dst = sqlite3.connect('$DB')
src.backup(dst)
dst.close()
src.close()
"
  compose exec -T -u 0 backend rm -f "$TMP" || true
  compose restart backend # fresh connections to the restored file
  compose up -d --wait frontend
  echo "Restore OK: $file"
else
  echo "usage: scripts/backup-db.sh [--restore FILE]" >&2
  exit 2
fi
