#!/usr/bin/env python3
"""Bounded local quality checks. No targets, credentials or rates from arguments."""

import base64
import http.client
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]

BASE = [
    "docker",
    "compose",
    "-p",
    "agora-e2e",
    "-f",
    "compose.yaml",
    "-f",
    "compose.e2e.yaml",
    "-f",
    # Scripted answers (the CI model): no key, no download, no model load.
    "deploy/ci/compose.yaml",
]
LAYER = [*BASE, "-f", "deploy/compose.audit.yaml", "-f", "-"]
HOST = "127.0.0.1"
PORT = 8788


def request(headers, *, path="/", method="GET", api=False):
    start = time.monotonic()
    client = http.client.HTTPConnection(HOST, 8100 if api else PORT, timeout=8)
    try:
        client.request(method, path, headers=headers)
        response = client.getresponse()
        response.read()
        return response.status, response.headers, (time.monotonic() - start) * 1000
    finally:
        client.close()


def browser_test(credentials):
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        try:
            pages = []
            violations = []
            responses = Counter()
            for name, password in credentials.items():
                context = browser.new_context(
                    http_credentials={"username": name, "password": password}
                )
                page = context.new_page()
                page.on(
                    "response", lambda response: responses.update([response.status])
                )
                page.on(
                    "console",
                    lambda msg: (
                        violations.append(msg.type)
                        if "Content Security Policy" in msg.text
                        else None
                    ),
                )
                page.goto(f"http://{HOST}:{PORT}")
                expect(
                    page.get_by_role("button", name="How it works", exact=True)
                ).to_be_visible(timeout=15000)
                pages.append(page)

            # A set-up answer is saved as the workspace's draft: the owner
            # finds it again after a reload, and the guest never sees it.
            title = "Fictional audit talk"

            def new_negotiation(page):
                page.get_by_role("button", name="My negotiations", exact=True).click()
                page.get_by_role("button", name="New negotiation", exact=True).click()

            owner, guest = pages
            new_negotiation(owner)
            answer = owner.get_by_placeholder("Type your answer…")
            answer.fill(title)
            answer.press("Enter")
            expect(owner.get_by_text(title, exact=True)).to_be_visible()
            expect(
                owner.get_by_text("Who are you negotiating with?", exact=False)
            ).to_be_visible()
            try:
                guest.reload()
                new_negotiation(guest)
                expect(guest.get_by_placeholder("Type your answer…")).to_be_enabled()
                expect(guest.get_by_text(title)).to_have_count(0)
            finally:
                owner.reload()
                new_negotiation(owner)
                owner.get_by_role("radio", name="Continue", exact=True).click()
                expect(owner.get_by_text(title, exact=True)).to_be_visible()
                owner.get_by_role("button", name="Discard", exact=True).click()
                owner.get_by_role("dialog").get_by_role(
                    "button", name="Discard", exact=True
                ).click()
                expect(
                    owner.get_by_text("What do you want to practise?")
                ).to_be_visible()
            # Leaving an open set-up asks first.
            guest.get_by_role("button", name="How it works", exact=True).click()
            guest.get_by_role("button", name="Yes, leave", exact=True).click()
            expect(guest.get_by_role("heading", name="How it works")).to_be_visible()
            expect(guest.get_by_text("Pick what to practise")).to_be_visible()
            assert not violations, f"CSP violations: {len(violations)}"
            print("Two authenticated Chromium contexts and workspace separation OK")
        finally:
            print(
                "Browser responses", dict(responses), "CSP violations", len(violations)
            )
            browser.close()


def batch(n, workers, headers, api=False):
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(
            pool.map(
                lambda _: request(headers, path="/scenarios" if api else "/", api=api),
                range(n),
            )
        )
    elapsed = time.monotonic() - start
    counts = Counter(row[0] for row in rows)
    samples = sorted(row[2] for row in rows if row[0] == 200)
    print(
        f"{'API' if api else 'Gateway'} n={n} concurrency={workers} "
        f"elapsed={elapsed:.2f}s statuses={dict(counts)} "
        f"p95(200)={samples[(len(samples) * 95 - 1) // 100]:.1f}ms"
    )
    assert all(row[1]["Retry-After"] for row in rows if row[0] == 429)
    return counts


def practice_batch():
    """Four simultaneous trainees, three scripted sessions each, on tmpfs."""

    def call(method, path, status, body=None):
        client = http.client.HTTPConnection(HOST, 8100, timeout=20)
        try:
            client.request(
                method,
                path,
                body=json.dumps(body) if body else None,
                headers={"Content-Type": "application/json"},
            )
            response = client.getresponse()
            assert response.status == status, (path, response.status)
            return json.loads(response.read()) if status != 204 else None
        finally:
            client.close()

    sid = call("GET", "/scenarios", 200)[0]["id"]

    def trainee(_):
        t = time.monotonic()
        attempt = call("POST", f"/scenarios/{sid}/attempts", 201)
        path = f"/attempts/{attempt['id']}"
        try:
            for message in ("What is your offer?", "Is there any flexibility?"):
                reply = call("POST", path + "/rounds", 201, {"user_message": message})
                assert reply["reply_source"] == "ai"
            call("POST", path + "/close", 200, {"outcome": "DEAL"})
            assert call("GET", path + "/outcome", 200)
            review = call("POST", path + "/feedback", 201)
            assert len(review["rounds"]) == 2 and review["model"] == "scripted"
        finally:
            call("DELETE", path, 204)
        return time.monotonic() - t

    with ThreadPoolExecutor(max_workers=4) as pool:
        timings = list(pool.map(trainee, range(12)))
    assert not call("GET", "/attempts", 200)
    print(
        f"12 two-round sessions with feedback, "
        f"concurrency=4, slowest={max(timings):.2f}s"
    )


def exercise(credentials):
    auth = (
        "Basic "
        + base64.b64encode(("grader:" + credentials["grader"]).encode()).decode()
    )
    headers = {"Authorization": auth}
    for path in ["/", "/_stcore/health", "/_stcore/stream"]:
        assert request({}, path=path)[0] == 401
    assert request({"Host": "invalid.example"})[0] == 421
    assert request({"Host": "audit.trycloudflare.com"})[0] == 403
    status, remote, _ = request(
        {**headers, "Host": "audit.trycloudflare.com", "X-Forwarded-Proto": "https"}
    )
    assert status == 200 and remote["Strict-Transport-Security"] == "max-age=86400"
    assert request(headers, method="POST")[0] == 405
    status, meta, _ = request(headers)
    assert status == 200, status
    assert meta["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in meta["Content-Security-Policy"]
    assert "no-store" in meta["Cache-Control"]
    assert "nosniff" == meta["X-Content-Type-Options"]
    print("Auth, proxy boundaries, write restrictions and headers OK")
    browser_test(credentials)
    assert batch(160, 12, {}, api=True) == {200: 160}
    practice_batch()
    time.sleep(10.2)
    assert batch(80, 8, headers) == {200: 80}
    counts = batch(320, 16, headers)
    assert set(counts) == {200, 429}
    time.sleep(10.2)
    assert request(headers)[0] == 200
    print("Gateway recovered after the 10 s budget window")


def audit_tls(directory, credentials):
    factors = directory / "factors"
    factors.mkdir(mode=0o700)
    for login in credentials:
        seed = base64.b32encode(secrets.token_bytes(20)).decode()
        (factors / f"{login}.totp").write_text(seed)
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            "key.pem",
            "-out",
            "cert.pem",
        ],
        cwd=directory,
        check=True,
        stderr=subprocess.PIPE,
    )
    (directory / "Caddyfile").write_text(
        # IP-literal clients omit SNI. Select the single loopback certificate.
        Path("deploy/Caddyfile")
        .read_text()
        .replace("auto_https off", "auto_https off\n    default_sni 127.0.0.1")
        + """
https://127.0.0.1:8443 {
    tls /etc/caddy/cert.pem /etc/caddy/key.pem
    reverse_proxy 127.0.0.1:8080 {
        header_up Host audit.trycloudflare.com
        header_up X-Forwarded-Proto https
    }
}
"""
    )


def main():
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit("Run with standard Python, without arguments.")
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "deploy"))
    import workspaces

    os.environ.update(COMPOSE_PROFILES="", DEMO_HOST="", POSTHOG_API_KEY="")
    if subprocess.check_output([*BASE, "ps", "-aq"]).strip():
        raise SystemExit("The isolated stack is busy.")
    credentials = {name: secrets.token_urlsafe(24) for name in ("grader", "visitor")}
    with tempfile.TemporaryDirectory() as directory:
        run(Path(directory), credentials, workspaces)


def run(directory, credentials, workspaces):
    audit_tls(directory, credentials)
    env = dict(
        os.environ,
        AGORA_GUARD_UID=str(os.getuid()),
        AUDIT_FACTORS=str(directory / "factors"),
        AUDIT_TLS=str(directory),
        AUDIT_HASH=workspaces.hash_password(credentials["grader"]),
        AUDIT_LOGINS="visitor " + workspaces.hash_password(credentials["visitor"]),
    )
    overlay = workspaces.overlay(["visitor"], testing=True)

    def layered(*args):
        subprocess.run([*LAYER, *args], input=overlay, text=True, env=env, check=True)

    try:
        subprocess.run([*BASE, "up", "--build", "-d", "--wait"], check=True)
        layered("up", "--build", "-d", "--wait")
        exercise(credentials)
        subprocess.run(
            [
                "uv",
                "run",
                "--project",
                "deploy/identity",
                "--locked",
                "python",
                "deploy/identity/check_tls.py",
                str(directory),
            ],
            input=json.dumps(credentials),
            text=True,
            check=True,
        )
        subprocess.run(
            [
                "uv",
                "run",
                "--project",
                "ai-service",
                "--locked",
                "python",
                "deploy/check_vault.py",
            ],
            check=True,
        )
    except Exception:
        layered("logs", "--tail", "12", "guard")
        raise
    finally:
        try:
            layered("down", "-v")
        finally:
            subprocess.run(
                ["docker", "compose", "-p", "agora-e2e", "down", "-v"], check=True
            )


if __name__ == "__main__":
    main()
