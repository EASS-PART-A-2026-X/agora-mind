"""Run three HTTP services in one Render Free container; expose only the UI."""

import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
children: list[subprocess.Popen] = []
stopping = False


def stop(_signum=None, _frame=None):
    global stopping
    stopping = True


def healthy(url: str) -> bool:
    try:
        with HTTP.open(url, timeout=2) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def wait_ready(url: str, child: subprocess.Popen):
    deadline = time.monotonic() + 120
    while not stopping and child.poll() is None:
        if healthy(url):
            return
        if time.monotonic() >= deadline:
            raise RuntimeError("A service did not become ready within 120 seconds")
        time.sleep(0.25)
    raise RuntimeError("A service stopped during startup")


def launch(service: str, args: list[str], env: dict[str, str]):
    directory = ROOT / service
    child = subprocess.Popen(
        [str(directory / ".venv/bin/python"), *args],
        cwd=directory,
        env=env,
        start_new_session=True,
    )
    children.append(child)
    return child


def shutdown():
    for child in reversed(children):
        if child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    deadline = time.monotonic() + 15
    for child in reversed(children):
        try:
            child.wait(timeout=max(0.01, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()


def main() -> int:
    port = int(os.getenv("PORT", "10000"))
    if not 1024 <= port <= 65535 or port in (8000, 8001):
        raise ValueError("PORT must be 1024..65535, excluding 8000 and 8001")
    urls = (
        "http://127.0.0.1:8001/health",
        "http://127.0.0.1:8000/health",
        f"http://127.0.0.1:{port}/_stcore/health",
    )
    if sys.argv[1:] == ["--health"]:
        return 0 if all(healthy(url) for url in urls) else 1

    model = os.getenv("AI_MODEL", "").strip()
    if not model or model == "offline":
        raise ValueError("Set AI_MODEL to groq:<model-id> for the live demo")
    if model.startswith("groq:") and not os.getenv("GROQ_API_KEY", "").strip():
        raise ValueError("Set GROQ_API_KEY in Render Environment before deploying")
    daily_limit = int(os.getenv("AI_DAILY_REQUEST_LIMIT", "200"))
    if daily_limit < 1:
        raise ValueError("AI_DAILY_REQUEST_LIMIT must be a positive integer")

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    shared = {
        **os.environ,
        "AI_LOCAL_INFERENCE": os.getenv("AI_LOCAL_INFERENCE", "0"),
        "POSTHOG_API_KEY": "",
        "POSTHOG_HOST": "",
    }
    ai_env = {**shared, "AI_DAILY_REQUEST_LIMIT": str(daily_limit)}
    private_env = {key: value for key, value in shared.items() if key != "GROQ_API_KEY"}
    try:
        ai = launch(
            "ai-service",
            ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8001"],
            ai_env,
        )
        wait_ready(urls[0], ai)
        backend = launch(
            "backend",
            ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
            {
                **private_env,
                "AI_SERVICE_URL": "http://127.0.0.1:8001",
                "DATABASE_URL": "sqlite:////app/data/demo.db",
            },
        )
        wait_ready(urls[1], backend)
        hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
        frontend = launch(
            "frontend",
            ["-m", "streamlit", "run", "streamlit_app.py"],
            {
                **private_env,
                "BACKEND_URL": "http://127.0.0.1:8000",
                "AGORA_DEMO": "1",
                "STREAMLIT_SERVER_ADDRESS": "0.0.0.0",
                "STREAMLIT_SERVER_PORT": str(port),
                "STREAMLIT_SERVER_ALLOWED_HOSTS": f"localhost 127.0.0.1 {hostname}",
                "STREAMLIT_SERVER_ENABLE_AGENT_API": "false",
                "STREAMLIT_SERVER_ENABLE_CORS": "true",
                "STREAMLIT_SERVER_ENABLE_XSRF_PROTECTION": "true",
                "STREAMLIT_SERVER_FILE_WATCHER_TYPE": "none",
                "STREAMLIT_SERVER_MAX_UPLOAD_SIZE": "1",
                "STREAMLIT_SERVER_MAX_MESSAGE_SIZE": "4",
                "STREAMLIT_SERVER_DISCONNECTED_SESSION_TTL": "60",
                "STREAMLIT_CLIENT_SHOW_ERROR_DETAILS": "none",
            },
        )
        wait_ready(urls[2], frontend)
        print("All three demo services ready.", flush=True)
        while not stopping:
            if any(child.poll() is not None for child in children):
                raise RuntimeError("A demo service exited; stopping the container")
            time.sleep(0.25)
        return 0
    finally:
        shutdown()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as error:
        # Fixed configuration/lifecycle messages only; never dump environment.
        print(f"Demo startup failed: {error}", file=sys.stderr)
        sys.exit(1)
