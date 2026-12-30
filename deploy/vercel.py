"""Publish React to Vercel Hobby and keep its public API connected to this Mac.

No provider keys leave the AI container. The bridge key authorizes only route
registration, never access to the Vercel account. All health probes are reads.
"""

import fcntl
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "deploy/.env.vercel"
PID = ROOT / "deploy/.env.vercel.pid"
LOG = ROOT / "deploy/.env.vercel.log"
LOCK = ROOT / "deploy/.env.vercel.lock"
SCRIPT = Path(__file__).resolve()
ORIGIN = "https://agora-mind-capitan-ronik.vercel.app"
SCOPE = "capitan-ronik"
CLI = ["npx", "--yes", "vercel"]
stopping = False


def settings():
    value = json.loads(CONFIG.read_text())
    if (
        value.get("origin") != ORIGIN
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", value.get("key", ""))
        or CONFIG.stat().st_mode & 0o077
    ):
        raise RuntimeError("Invalid or exposed private Vercel bridge settings")
    return value


def cli(*args, data=None):
    result = subprocess.run(
        [*CLI, *args, "--scope", SCOPE],
        check=False,
        cwd=ROOT / "frontend-web",
        input=data,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        # CLI build errors are useful; redact the route key before showing any.
        message = result.stderr + result.stdout
        if CONFIG.exists():
            message = message.replace(settings()["key"], "[private bridge key]")
        raise RuntimeError(message[-4000:])
    return result.stdout


def request(path, body=None):
    config = settings()
    headers = {}
    if body is not None:
        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + config["key"],
        }
    req = urllib.request.Request(
        config["origin"] + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers,
    )
    # Never print the Request, its headers or the private configuration.
    with urllib.request.urlopen(req, timeout=20) as result:
        return json.load(result)


def current_tunnel():
    environment = {**os.environ, "AGORA_BRIDGE_REPAIR": "1"}
    for action in ("url", "fallback"):
        if stopping:
            raise RuntimeError("Bridge watcher is stopping")
        result = subprocess.run(
            [sys.executable, "deploy/demo", action],
            check=False,
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            timeout=180,
        )
        urls = re.findall(
            r"https://[a-z0-9-]+\.(?:app\.lhr\.life|trycloudflare\.com|[a-z0-9-]+\.ts\.net)\b",
            result.stdout,
        )
        if result.returncode == 0 and urls:
            return urls[-1]
    raise RuntimeError("No verified public tunnel; check deploy/demo status")


def sync():
    upstream = current_tunnel()
    if request("/api/_bridge", {"url": upstream}).get("status") != "ok":
        raise RuntimeError("Vercel did not accept the verified practice server")
    if request("/api/health").get("status") != "ok":
        raise RuntimeError("Vercel API health failed")
    print("Vercel API connected to the public practice server.", flush=True)
    return upstream


def running():
    if not PID.exists() or not PID.read_text().strip().isdigit():
        return False
    number = int(PID.read_text().strip())
    result = subprocess.run(
        ["ps", "-p", str(number), "-o", "command="],
        check=False,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and f"{SCRIPT} watch" in result.stdout


def stop(*_):
    global stopping
    stopping = True


def watch():
    global stopping
    stopping = False
    with LOCK.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("A Vercel bridge watcher is already running") from None
        PID.write_text(str(os.getpid()))
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        # Prevent idle sleep only while this explicitly started watcher runs.
        subprocess.Popen(
            ["caffeinate", "-i", "-w", str(os.getpid())],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        last_url, renewed = None, 0
        try:
            while not stopping:
                try:
                    demo = (ROOT / "deploy/.env.demo").read_text().splitlines()
                    if not all(
                        flag in demo for flag in ("DEMO_REACT=1", "DEMO_PUBLIC=1")
                    ):
                        print(
                            "Public React mode disabled; bridge watcher stopped.",
                            flush=True,
                        )
                        break
                    upstream = current_tunnel()
                    if stopping:
                        break
                    healthy = False
                    try:
                        healthy = request("/api/health").get("status") == "ok"
                    except (OSError, ValueError):
                        pass
                    if (
                        upstream != last_url
                        or not healthy
                        or time.monotonic() - renewed >= 300
                    ):
                        if stopping:
                            break
                        request("/api/_bridge", {"url": upstream})
                        last_url, renewed = upstream, time.monotonic()
                        print(
                            time.strftime("%Y-%m-%d %H:%M:%S"),
                            "Public API registration refreshed.",
                            flush=True,
                        )
                except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
                    print(
                        time.strftime("%Y-%m-%d %H:%M:%S"),
                        "Bridge unavailable; retrying after 30 seconds.",
                        flush=True,
                    )
                for _ in range(30):
                    if stopping:
                        break
                    time.sleep(1)
        finally:
            PID.unlink(missing_ok=True)


def start():
    settings()
    if running():
        sync()
        print("Vercel bridge watcher is already running.")
        return
    sync()
    with LOG.open("ab") as log:
        subprocess.Popen(
            [sys.executable, str(SCRIPT), "watch"],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
            close_fds=True,
        )
    print("Started the Vercel bridge watcher; this Mac stays awake while it runs.")


def shutdown():
    if running():
        number = int(PID.read_text().strip())
        # start() creates a dedicated session. Stop repair subprocesses as well
        # so a manual hide cannot be followed by a late tunnel reconnection.
        if os.getpgid(number) == number:
            os.killpg(number, signal.SIGTERM)
        else:
            os.kill(number, signal.SIGTERM)
        for _ in range(50):
            if not running():
                break
            time.sleep(0.1)
    if CONFIG.exists():
        try:
            request("/api/_bridge", {"url": None})
        except (OSError, ValueError):
            pass
    print("Stopped Vercel bridge renewal.")


def publish():
    if not CONFIG.exists():
        with CONFIG.open("x") as output:
            json.dump({"origin": ORIGIN, "key": secrets.token_urlsafe(32)}, output)
    config = settings()
    cli("link", "--yes", "--project", "agora-mind")
    cli(
        "env",
        "add",
        "AGORA_BRIDGE_KEY",
        "--environment",
        "production",
        "--sensitive",
        "--force",
        "--yes",
        data=config["key"],
    )
    # User explicitly requested public entry; no Vercel account required for visitors.
    cli(
        "api",
        "/v9/projects/agora-mind",
        "-X",
        "PATCH",
        "--input",
        "-",
        data=json.dumps(
            {"ssoProtection": None, "nodeVersion": "24.x", "framework": "vite"}
        ),
    )
    deployed = cli("--prod", "--yes")
    urls = re.findall(r"https://[a-z0-9-]+\.vercel\.app", deployed)
    if not urls:
        raise RuntimeError("No deployment URL returned by Vercel")
    cli("alias", "set", urls[-1], ORIGIN.removeprefix("https://"))
    start()
    print(ORIGIN)


def main():
    os.umask(0o077)
    args = sys.argv[1:]
    if args == ["publish"]:
        publish()
    elif args == ["sync"]:
        sync()
    elif args == ["start"]:
        start()
    elif args == ["watch"]:
        watch()
    elif args == ["stop"]:
        shutdown()
    elif args == ["status"]:
        print("Watcher running:", running())
        print("Public API status:", request("/api/health").get("status"))
        print(ORIGIN)
    else:
        raise SystemExit(
            "Usage: python3 deploy/vercel.py publish|sync|start|stop|status"
        )


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        raise SystemExit(str(error)) from None
