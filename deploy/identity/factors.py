"""Second factor for the protected demo. Trust only Caddy's private network."""

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from collections import OrderedDict, deque
from pathlib import Path
from urllib.parse import parse_qs, urlencode

import httpx
import jwt
import pyotp
from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

router = APIRouter()
log = logging.getLogger("uvicorn.error")
STORE = Path("/run/factors")
COOKIE = "__Host-agora"
STATE = "__Host-agora-state"
TTL = 1800
sessions = OrderedDict()
pending = OrderedDict()
last_step = {}
attempts = {}
# After a restart, wait for the next time step before accepting an OTP
# from the previous process. An already-consumed code stays unusable.
started_step = int(time.time()) // 30


def identity(request):
    name = request.headers.get("x-agora-principal", "")
    host = request.headers.get("x-agora-host", "").lower()
    if not re.fullmatch("[a-z][a-z0-9]{1,19}", name) or not re.fullmatch(
        r"[a-z0-9.-]{1,253}", host
    ):
        return None
    return name, host


def remember(store, payload, ttl):
    now = time.monotonic()
    while store and (len(store) >= 64 or next(iter(store.values()))[0] <= now):
        store.popitem(last=False)
    token = secrets.token_urlsafe(32)
    store[token] = (now + ttl, payload)
    return token


def allowed(request):
    subject = identity(request)
    if not subject:
        return False
    if subject[1] in ("localhost", "127.0.0.1"):
        return True
    entry = sessions.get(request.cookies.get(COOKIE))
    return bool(entry and entry[0] > time.monotonic() and entry[1] == subject)


def cookie(reply, name, value, lifetime):
    reply.set_cookie(
        name,
        value,
        max_age=lifetime,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return reply


def complete(subject):
    return cookie(
        RedirectResponse("/", 303), COOKIE, remember(sessions, subject, TTL), TTL
    )


def verify_code(name, code):
    now = time.time()
    recent = attempts.setdefault(name, deque())
    while recent and recent[0] <= now - 60:
        recent.popleft()
    if len(recent) >= 5:
        return 429
    recent.append(now)
    seed = (STORE / f"{name}.totp").read_text().strip()
    if not re.fullmatch("[A-Z2-7]{32}", seed):
        return 503
    current = int(now) // 30
    if not re.fullmatch("[0-9]{6}", code):
        return 403
    if current <= last_step.get(name, started_step):
        return 403
    if not pyotp.TOTP(seed).verify(code, for_time=int(now)):
        return 403
    last_step[name] = current
    return 200


def screen(message="", status=200):
    return HTMLResponse(
        """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verify your login · Agora Mind</title>
<style>
*{box-sizing:border-box}body{background:#faf0e1;color:#211c17;margin:0;
font:17px/1.5 system-ui,sans-serif;display:grid;place-items:center;min-height:100svh}
main{width:min(92%,27rem);padding:clamp(22px,5vw,42px);background:#fffcf6;
border:1px solid #ddcab4;box-shadow:0 15px 45px #62361319;border-radius:24px}
b{color:#ad3b0d;font-size:1.35rem}h1{line-height:1.08;letter-spacing:-.04em}
input,button{font:inherit;padding:14px;width:100%;border-radius:14px}
input{border:1px solid #9d8168;letter-spacing:.3em;font-size:24px;margin:8px 0 18px}
button{color:white;background:#064756;font-weight:600;border:none;cursor:pointer}
[role=alert]{color:#943d1b}small{color:#645244}
</style><main><b>Agora Mind</b><h1>Verify your login</h1>
<p>Enter the current code from your authenticator app.</p>
<div role="alert">"""
        + message
        + """</div>
<form action="/_access/verify" method="post"><label>Six-digit code
<input name="code" autocomplete="one-time-code" inputmode="numeric"
pattern="[0-9]{6}" maxlength="6" required autofocus></label>
<button>Continue</button></form>
<small>Codes refresh every 30 seconds. Your session lasts 30 minutes.</small>
</main></html>""",
        status_code=status,
    )


def google_config(subject):
    # An optional Google binding is an additional requirement, never a
    # fallback for a failed TOTP. A malformed configuration fails closed.
    path = STORE / "google.json"
    if not path.exists():
        if os.getenv("GOOGLE_CONFIG_REQUIRED") == "1":
            raise ValueError()
        return None
    config = json.loads(path.read_text())
    subjects = config["subjects"]
    if not isinstance(subjects, dict):
        raise ValueError()
    if subject[0] not in subjects:
        return None
    if (
        subject[1] != config["host"]
        or not config["client_id"]
        or not config["client_secret"]
        or not subjects[subject[0]]
    ):
        raise ValueError()
    return config


def start_google(subject, conf):
    verifier = secrets.token_urlsafe(48)
    nonce = secrets.token_urlsafe(24)
    state = remember(pending, (subject, nonce, verifier), 300)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    params = urlencode(
        {
            "client_id": conf["client_id"],
            "response_type": "code",
            "scope": "openid",
            "redirect_uri": f"https://{subject[1]}/_access/callback",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    reply = RedirectResponse(
        "https://accounts.google.com/o/oauth2/v2/auth?" + params, 303
    )
    return cookie(reply, STATE, state, 300)


@router.get("/_access/verify")
async def prompt(request: Request):
    if not identity(request):
        return Response(status_code=403)
    return screen()


@router.post("/_access/verify")
async def verify(request: Request):
    subject = identity(request)
    if not subject or request.headers.get("origin") != "https://" + subject[1]:
        return Response(status_code=403)
    if request.headers.get("content-type", "").split(";")[0] != (
        "application/x-www-form-urlencoded"
    ):
        return Response(status_code=415)
    raw = await request.body()
    if len(raw) > 128:
        return Response(status_code=413)
    code = parse_qs(raw.decode(errors="replace")).get("code", [""])[0]
    try:
        status = verify_code(subject[0], code)
        if status == 429:
            reply = screen("Too many attempts. Wait a minute and try again.", status)
            reply.headers["Retry-After"] = "60"
            return reply
        if status != 200:
            log.warning("security event=verification_denied")
            return screen("Wait for a new code and try again.", status)
        config = google_config(subject)
        return start_google(subject, config) if config else complete(subject)
    except (OSError, ValueError, TypeError, KeyError):
        return screen("Verification unavailable. Contact the demo owner.", 503)


async def google_claims(client, conf, code, verifier):
    token = await client.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": conf["client_id"],
            "code_verifier": verifier,
            "client_secret": conf["client_secret"],
            "grant_type": "authorization_code",
            "redirect_uri": f"https://{conf['host']}/_access/callback",
        },
    )
    token.raise_for_status()
    encoded = token.json()["id_token"]
    kid = jwt.get_unverified_header(encoded)["kid"]
    response = await client.get("https://www.googleapis.com/oauth2/v3/certs")
    response.raise_for_status()
    key = jwt.PyJWKSet.from_dict(response.json())[kid]
    return jwt.decode(
        encoded,
        key.key,
        algorithms=["RS256"],
        audience=conf["client_id"],
        issuer=["accounts.google.com", "https://accounts.google.com"],
        options={
            "require": ["sub", "nonce", "exp", "iat", "iss", "aud"],
            "strict_aud": True,
        },
    )


@router.get("/_access/callback")
async def callback(request: Request):
    state = request.query_params.get("state", "")
    code = request.query_params.get("code")
    if (
        not code
        or not state.isascii()
        or not request.cookies.get(STATE, "").isascii()
        or not hmac.compare_digest(state, request.cookies.get(STATE, ""))
    ):
        return Response(status_code=403)
    entry = pending.pop(state, None)
    if not entry or time.monotonic() >= entry[0]:
        return Response(status_code=403)
    subject, nonce, verifier = entry[1]
    if identity(request) != subject:
        return Response(status_code=403)
    try:
        conf = google_config(subject)
        async with httpx.AsyncClient(timeout=6, trust_env=False) as client:
            claims = await google_claims(client, conf, code, verifier)
        if (
            claims["nonce"] != nonce
            or claims["sub"] != conf["subjects"][subject[0]]
            or claims.get("azp", conf["client_id"]) != conf["client_id"]
        ):
            raise ValueError()
    except (OSError, ValueError, TypeError, KeyError, httpx.HTTPError, jwt.PyJWTError):
        return screen("Google verification failed. Start again.", 403)
    reply = complete(subject)
    reply.delete_cookie(STATE, secure=True, httponly=True)
    return reply
