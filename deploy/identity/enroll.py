"""Display an authenticator QR only on the owner's interactive terminal."""

import re
import sys
from pathlib import Path

import pyotp
import segno

account = sys.argv[1]
if not sys.stdout.isatty() or not re.fullmatch("[a-z][a-z0-9]{1,19}", account):
    sys.exit("Open a private terminal to enroll. Do not pipe or record the QR.")
seed = (Path("deploy/.env.factors") / (account + ".totp")).read_text().strip()
uri = pyotp.TOTP(seed).provisioning_uri(account, issuer_name="Agora Mind")
print("Scan privately with your authenticator. Treat this QR like a permanent key.")
segno.make(uri, micro=False).terminal(compact=True)
