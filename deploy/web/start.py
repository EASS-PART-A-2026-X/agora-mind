"""Supervise the unchanged backend and AI service plus the public API gateway."""

import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path("/app")
children = []
stopping = False


def stop(*_):
    global stopping
    stopping = True


def healthy(url):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.status == 200
    except OSError:
        return False


def main():
    port = int(os.getenv("PORT", "10000"))
    if not 1024 <= port <= 65535 or port in (8000, 8001):
        raise ValueError("Invalid public port")
    if sys.argv[1:] == ["--health"]:
        return 0 if healthy(f"http://127.0.0.1:{port}/healthz") else 1
    model = os.getenv("AI_MODEL", "").strip()
    if not model or model == "offline":
        raise ValueError("Set AI_MODEL")
    if model.startswith("groq:") and not os.getenv("GROQ_API_KEY", "").strip():
        raise ValueError("Set GROQ_API_KEY privately in Render")
    if not os.getenv("WEB_ALLOWED_ORIGINS", "").strip():
        raise ValueError("Set WEB_ALLOWED_ORIGINS to the exact Vercel HTTPS origin")
    if int(os.getenv("AI_DAILY_REQUEST_LIMIT", "100")) < 1:
        raise ValueError("Set a positive AI_DAILY_REQUEST_LIMIT")
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    shared = {k: v for k, v in os.environ.items() if not k.endswith("API_KEY")}
    shared.update(
        POSTHOG_API_KEY="",
        POSTHOG_HOST="",
        AI_LOCAL_INFERENCE=os.getenv("AI_LOCAL_INFERENCE", "0"),
    )
    specs = [
        (
            "ai-service",
            ["app.main:app", "--host", "127.0.0.1", "--port", "8001"],
            {
                **shared,
                "GROQ_API_KEY": os.getenv("GROQ_API_KEY", ""),
                "AI_DAILY_REQUEST_LIMIT": os.getenv("AI_DAILY_REQUEST_LIMIT", "100"),
            },
            "http://127.0.0.1:8001/health",
        ),
        (
            "backend",
            ["app.main:app", "--host", "127.0.0.1", "--port", "8000"],
            {
                **shared,
                "DATABASE_URL": "sqlite:////app/data/demo.db",
                "AI_SERVICE_URL": "http://127.0.0.1:8001",
            },
            "http://127.0.0.1:8000/health",
        ),
        (
            "backend",
            [
                "gateway:create_app",
                "--factory",
                "--app-dir",
                "/app/deploy/web",
                "--host",
                "0.0.0.0",
                "--port",
                str(port),
                "--no-access-log",
            ],
            {**shared, "WEB_BACKEND_URL": "http://127.0.0.1:8000"},
            f"http://127.0.0.1:{port}/healthz",
        ),
    ]
    try:
        for service, args, env, url in specs:
            child = subprocess.Popen(
                [str(ROOT / service / ".venv/bin/python"), "-m", "uvicorn", *args],
                cwd=ROOT / service,
                env=env,
                start_new_session=True,
            )
            children.append(child)
            deadline = time.monotonic() + 420
            while not healthy(url):
                if stopping or child.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("A demo process did not start")
                time.sleep(1)
        print("Backend, AI and web gateway ready.", flush=True)
        while not stopping:
            if any(c.poll() is not None for c in children):
                raise RuntimeError("A demo process stopped")
            time.sleep(1)
    finally:
        for child in reversed(children):
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        deadline = time.monotonic() + 15
        for child in children:
            try:
                child.wait(timeout=max(0.01, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError):
        print(
            "Demo startup failed. Check model, origin and process configuration.",
            file=sys.stderr,
        )
        sys.exit(1)
