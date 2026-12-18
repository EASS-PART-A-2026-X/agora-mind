"""Integration check for the temporary TLS edge, never the live demo."""

import base64
import http.client
import json
import secrets
import ssl
import sys
import time
from http.cookies import SimpleCookie
from pathlib import Path

import pyotp

if not __debug__:
    sys.exit("Checks require assertions.")
directory = Path(sys.argv[1])
credentials = json.load(sys.stdin)
ctx = ssl.create_default_context(cafile=str(directory / "cert.pem"))
ctx.minimum_version = ssl.TLSVersion.TLSv1_2


def fetch(path, name="grader", body=None, cookie="", websocket=False):
    conn = http.client.HTTPSConnection("127.0.0.1", 8789, context=ctx, timeout=8)
    login = base64.b64encode(f"{name}:{credentials[name]}".encode()).decode()
    headers = {
        "Authorization": "Basic " + login,
        "Origin": "https://audit.trycloudflare.com",
        "Cookie": cookie,
    }
    if websocket:
        headers.update(
            {
                "Connection": "Upgrade",
                "Upgrade": "websocket",
                "Sec-WebSocket-Version": "13",
                "Sec-WebSocket-Protocol": "streamlit",
                "Sec-WebSocket-Key": base64.b64encode(secrets.token_bytes(16)).decode(),
            }
        )
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    try:
        conn.request("POST" if body else "GET", path, body, headers)
        reply = conn.getresponse()
        return reply.status, reply.headers, reply.read()
    finally:
        conn.close()


status, headers, page = fetch("/")
assert status == 200 and b"Verify your login" in page, status
assert headers["Strict-Transport-Security"] == "max-age=86400"
assert fetch("/_stcore/stream", websocket=True)[0] == 403
assert fetch("/_stcore/health")[0] == 403
assert fetch("/_access/verify", body="code=bad")[0] == 403
# Begin in a fresh interval, independent of the time the guard started.
time.sleep(30.5 - time.time() % 30)
seed = (directory / "factors/grader.totp").read_text().strip()
body = "code=" + pyotp.TOTP(seed).now()
status, headers, _ = fetch("/_access/verify", body=body)
assert status == 303, status
auth = SimpleCookie(headers["Set-Cookie"])["__Host-agora"]
assert auth["httponly"] and auth["secure"] and auth["samesite"].lower() == "lax"
cookie = "__Host-agora=" + auth.value
assert fetch("/_access/verify", body=body)[0] == 403
assert fetch("/_stcore/health", cookie=cookie)[0] == 200
assert fetch("/_stcore/health", name="visitor", cookie=cookie)[0] == 403
assert fetch("/_stcore/stream", cookie=cookie, websocket=True)[0] == 101
print("TLS, MFA, secure cookie, replay rejection and account-bound WebSockets OK")
