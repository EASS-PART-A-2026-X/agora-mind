"""Use a temporary key and a snapshot from the dedicated E2E stack only."""

import os
import subprocess
import tempfile
from pathlib import Path

import vault
from cryptography.exceptions import InvalidTag

if not __debug__:
    raise SystemExit("Assertions must be enabled")

cmd = [
    "docker",
    "compose",
    "-p",
    "agora-e2e",
    "-f",
    "compose.yaml",
    "-f",
    "compose.e2e.yaml",
    "exec",
    "-T",
    "backend",
    "python",
    "-c",
]
mounts = subprocess.check_output([*cmd, "print(open('/proc/mounts').read())"])
if b" /app/data tmpfs " not in mounts:
    raise SystemExit("Restore rehearsal requires the temporary database.")
data = subprocess.check_output([*cmd, vault.EXPORT])
os.umask(0o077)
with tempfile.TemporaryDirectory() as directory:
    vault.KEY = Path(directory) / "key"
    secret = vault.key(create=True)
    sealed = vault.seal(data, "grader", secret)
    assert sealed != vault.seal(data, "grader", secret)
    assert b"SQLite format 3" not in sealed
    for name, content in [
        ("visitor", sealed),
        ("grader", sealed[:-1] + bytes([sealed[-1] ^ 1])),
    ]:
        try:
            vault.unseal(content, name, secret)
        except InvalidTag:
            continue
        raise AssertionError("The invalid backup was accepted.")
    restored = vault.unseal(sealed, "grader", vault.key())
    assert restored == data
    subprocess.run([*cmd, vault.IMPORT], input=restored, check=True)
    vault.validate(subprocess.check_output([*cmd, vault.EXPORT]))
print("Encrypted backup, tamper rejection, ownership and SQLite restore OK")
