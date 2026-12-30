"""Provision a bounded set of private demo accounts, one app pair per login."""

import re
import secrets
import subprocess
import sys
from pathlib import Path

ACCOUNTS = Path("deploy/.env.accounts")
LIMIT = 4


def valid_name(name):
    return name != "grader" and re.fullmatch("[a-z][a-z0-9]{1,19}", name)


def hash_password(password):
    digest = subprocess.run(
        [
            "docker",
            "run",
            "-i",
            "--rm",
            "--network",
            "none",
            "caddy:2.11.9-alpine",
            "caddy",
            "hash-password",
            "--algorithm",
            "bcrypt",
        ],
        input=password + "\n",
        text=True,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout.strip()
    if not re.fullmatch(r"\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}", digest):
        sys.exit("Invalid bcrypt output.")
    return digest


def accounts():
    entries = {}
    for path in sorted(ACCOUNTS.glob("*.hash")):
        digest = path.read_text().strip()
        if not valid_name(path.stem) or not re.fullmatch(
            r"\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}", digest
        ):
            raise SystemExit("Invalid workspace configuration.")
        entries[path.stem] = digest
    if len(entries) > LIMIT:
        raise SystemExit("Too many demo accounts.")
    return entries


def invite(name):
    if not valid_name(name) or len(accounts()) >= LIMIT:
        raise SystemExit(
            "Use 2–20 lowercase letters/digits, starting with a letter. "
            "Up to four guests. The grader name is reserved."
        )
    ACCOUNTS.mkdir(mode=0o700, exist_ok=True)
    if (ACCOUNTS / f"{name}.disabled").exists() or (ACCOUNTS / f"{name}.hash").exists():
        raise SystemExit("This name already owns data. Choose a new name.")
    password = secrets.token_urlsafe(24)
    digest = hash_password(password)
    secret = ACCOUNTS / f"{name}.password"
    with secret.open("x") as handle:
        handle.write(password + "\n")
    with (ACCOUNTS / f"{name}.hash").open("x") as handle:
        handle.write(digest + "\n")
    print(f"Private credentials created for {name} in {secret}.")


def logins(entries):
    return "\n".join(f"{name} {digest}" for name, digest in entries.items())


def overlay(names, *, testing=False, react=False):
    # Never extend the primary data mount, publish new ports, or share an
    # app network. The stateless, offline AI service has no persistent data.
    hosts = "localhost 127.0.0.1 *.trycloudflare.com *.app.lhr.life ${DEMO_HOST:-}"
    result = ["services:"]
    for name in names:
        if not valid_name(name):
            raise ValueError("Invalid workspace name")
        mount = (
            "type: tmpfs, target: /app/data, tmpfs: {mode: 01777}"
            if testing
            else f"type: volume, source: private-{name}, target: /app/data"
        )
        ui_config = (
            f"""    build:
      context: .
      dockerfile: frontend-web/Dockerfile
    environment:
      WEB_BACKEND_URL: http://store-{name}:8000
      WEB_ALLOWED_ORIGINS: http://localhost:8787
    command: ["/app/.venv/bin/python", "-m", "uvicorn", "gateway:create_app", "--factory", "--host", "0.0.0.0", "--port", "8501", "--no-access-log", "--no-proxy-headers"]
    healthcheck:
      test: ["CMD", "/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/healthz', timeout=2)"]
      interval: 30s
      timeout: 3s
      retries: 3
      start_period: 20s
      start_interval: 1s
"""
            if react
            else f"""    build: ./frontend
    environment:
      BACKEND_URL: http://store-{name}:8000
      AI_LOCAL_INFERENCE: "${{DEMO_LOCAL_MODEL:-0}}"
      AGORA_DEMO: "1"
      POSTHOG_API_KEY: ""
      STREAMLIT_CLIENT_SHOW_ERROR_DETAILS: none
      STREAMLIT_SERVER_ALLOWED_HOSTS: "{hosts}"
      STREAMLIT_SERVER_ENABLE_AGENT_API: "false"
      STREAMLIT_SERVER_ENABLE_CORS: "true"
      STREAMLIT_SERVER_ENABLE_XSRF_PROTECTION: "true"
      STREAMLIT_SERVER_FILE_WATCHER_TYPE: none
      STREAMLIT_SERVER_MAX_UPLOAD_SIZE: "1"
      STREAMLIT_SERVER_MAX_MESSAGE_SIZE: "4"
      STREAMLIT_SERVER_DISCONNECTED_SESSION_TTL: "60"
"""
        )
        result.append(f"""
  store-{name}:
    build: ./backend
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    environment:
      AI_SERVICE_URL: http://ai-service:8001
      AI_LOCAL_INFERENCE: "${{DEMO_LOCAL_MODEL:-0}}"
      POSTHOG_API_KEY: ""
    volumes:
      - {{{mount}}}
    networks: [room-{name}, {"default" if testing and not react else "model"}]
    mem_limit: 512m
    pids_limit: 128
    restart: unless-stopped
    depends_on:
      ai-service:
        condition: service_healthy
  ui-{name}:
{ui_config}    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    networks: [web, room-{name}]
    mem_limit: 768m
    pids_limit: 160
    restart: unless-stopped
    depends_on:
      store-{name}:
        condition: service_healthy""")
    result.append("networks:")
    result.extend(f"  room-{name}: {{internal: true}}" for name in names)
    if not testing:
        result.append("volumes:")
        result.extend(f"  private-{name}: {{}}" for name in names)
    return "\n".join(result) + "\n"
