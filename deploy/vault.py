"""Authenticated, per-workspace SQLite backups. No plaintext temporary file."""

import os
import re
import secrets
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

MAGIC = b"Agora Mind backup v1\n"
MAX = 128 * 1024 * 1024
KEY = Path("deploy/.env.backup-key")

# Executed by the database container's non-root Python. SQLite's backup API
# provides a consistent snapshot even if a negotiation changes concurrently.
EXPORT = """
import sqlite3, sys
live = sqlite3.connect('file:/app/data/app.db?mode=ro', uri=True)
assert live.execute('PRAGMA page_size').fetchone()[0] * live.execute(
    'PRAGMA page_count').fetchone()[0] <= 128 * 1024 * 1024
snap = sqlite3.connect(':memory:')
live.backup(snap)
data = snap.serialize()
# The live file is in WAL mode, and SQLite can't open a WAL snapshot from memory.
# Bytes 18 and 19 of the header hold the mode: 1 is a plain, standalone file.
sys.stdout.buffer.write(data[:18] + bytes([1, 1]) + data[20:])
"""

IMPORT = """
import sqlite3, sys
snap = sqlite3.connect(':memory:')
snap.deserialize(sys.stdin.buffer.read())
if snap.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
    sys.exit('Bad snapshot')
live = sqlite3.connect('file:/app/data/app.db?mode=rw', uri=True)
snap.backup(live)
"""


def key(create=False):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if create and not KEY.exists():
        with KEY.open("xb") as handle:
            handle.write(AESGCM.generate_key(bit_length=256))
        print(
            f"Keep a separate secure copy of {KEY}. Losing it prevents restore.",
            file=sys.stderr,
        )
    if KEY.is_symlink() or KEY.stat().st_mode & 0o077:
        raise SystemExit("The backup key must be private to its owner.")
    return KEY.read_bytes()


def validate(data):
    if len(data) > MAX or not data.startswith(b"SQLite format 3\x00"):
        raise ValueError("Invalid or oversized SQLite snapshot")
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(data)
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        db.execute("SELECT id FROM scenarios LIMIT 1")
    finally:
        db.close()


def seal(data, name, secret):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    validate(data)
    nonce = secrets.token_bytes(12)
    return MAGIC + nonce + AESGCM(secret).encrypt(nonce, data, MAGIC + name.encode())


def unseal(data, name, secret):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not data.startswith(MAGIC):
        raise ValueError("Expected an encrypted Agora Mind backup")
    i = len(MAGIC)
    snapshot = AESGCM(secret).decrypt(
        data[i : i + 12], data[i + 12 :], MAGIC + name.encode()
    )
    validate(snapshot)
    return snapshot


def main():
    os.umask(0o077)
    command, name, *paths = sys.argv[1:]
    if not re.fullmatch("[a-z][a-z0-9]{1,19}", name):
        sys.exit("Invalid workspace.")
    if command == "backup":
        data = seal(sys.stdin.buffer.read(MAX + 1), name, key(True))
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        path = Path("backups") / f"{name}-{stamp}.agora"
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(data)
        print(path)
    elif command == "read":
        with Path(paths[0]).open("rb") as handle:
            data = handle.read(MAX + 1024)
        sys.stdout.buffer.write(unseal(data, name, key()))
    else:
        raise SystemExit("Unknown vault action")


if __name__ == "__main__":
    from cryptography.exceptions import InvalidTag

    try:
        main()
    except (InvalidTag, ValueError, sqlite3.Error, OSError):
        sys.exit("Backup rejected. Check the file, key, permissions and workspace.")
