"""Rehearse React sharing with synthetic logins and tmpfs data; always tear down."""

import base64
import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy"))
import workspaces

BASE = "http://localhost:8603"
PUBLIC = "react-e2e.trycloudflare.com"

BROWSER_CHECK = r"""
const { chromium, expect } = require('./frontend-web/node_modules/@playwright/test');
const { mkdirSync } = require('node:fs');
(async () => {
  const browser = await chromium.launch({headless: true});
  try {
    const context = await browser.newContext({
      httpCredentials: {username: 'grader', password: 'react-e2e-only'},
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    mkdirSync('frontend-web/test-results', {recursive: true});
    for (const [device, width, height] of [['desktop', 1440, 1000], ['mobile', 390, 844]]) {
      await page.setViewportSize({width, height});
      await page.goto('http://localhost:8603/');
      await expect(page.locator('h1')).toContainText('What would you trade for more?');
      await expect(page.getByRole('link', {name: 'Start practising', exact: true})).toBeVisible();
      if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth))
        throw Error(`${device} has horizontal overflow`);
      await page.screenshot({path: `frontend-web/test-results/react-tunnel-${device}.png`, fullPage: true});
    }
    if (errors.length) throw Error(errors.join('\n'));
    console.log('Authenticated desktop/mobile browser checks passed.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


def request(path, *, user="grader", method="GET", body=None, headers=None, status=200):
    supplied = {"Origin": BASE, **(headers or {})}
    if user:
        supplied["Authorization"] = (
            "Basic " + base64.b64encode(f"{user}:react-e2e-only".encode()).decode()
        )
    if isinstance(body, dict):
        body = json.dumps(body).encode()
        supplied["Content-Type"] = "application/json"
    connection = http.client.HTTPConnection("localhost", 8603, timeout=150)
    try:
        connection.request(method, path, body=body, headers=supplied)
        response = connection.getresponse()
        content = response.read()
        assert response.status == status, (path, response.status, status, content[:200])
        return content, dict(response.getheaders())
    finally:
        connection.close()


def main():
    os.chdir(ROOT)
    existing = subprocess.check_output(
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            "label=com.docker.compose.project=agora-e2e",
        ]
    )
    if existing.strip():
        sys.exit("An agora-e2e stack already exists; stop it before this rehearsal.")
    digest = workspaces.hash_password("react-e2e-only")
    with tempfile.TemporaryDirectory(prefix="agora-react-e2e-") as directory:
        factors = Path(directory) / "factors"
        factors.mkdir(mode=0o700)
        for name in ("grader", "guest"):
            (factors / f"{name}.totp").write_bytes(
                base64.b32encode(secrets.token_bytes(20))
            )
        overlay = Path(directory) / "guests.yaml"
        overlay.write_text(workspaces.overlay(["guest"], testing=True, react=True))
        command = [
            "docker",
            "compose",
            "-p",
            "agora-e2e",
            "--project-directory",
            str(ROOT),
            "--env-file",
            os.devnull,
        ]
        for file in (
            "compose.yaml",
            "deploy/compose.prod.yaml",
            "compose.model.yaml",
            "deploy/compose.react.yaml",
            "compose.e2e.yaml",
            "deploy/react/compose.e2e.yaml",
            str(overlay),
        ):
            command.extend(["-f", file])
        environment = {
            **os.environ,
            "COMPOSE_PROFILES": "",
            "DEMO_PASSWORD_HASH": digest,
            "DEMO_EXTRA_LOGINS": f"guest {digest}",
            "DEMO_POSTHOG_API_KEY": "",
            "DEMO_POSTHOG_HOST": "",
            "DEMO_HOST": "",
            "DEMO_LOCAL_MODEL": "1",
            "AGORA_GUARD_UID": str(os.getuid() or 10001),
            "REACT_E2E_FACTORS": str(factors),
        }

        def compose(*args, capture=False):
            return subprocess.run(
                [*command, *args],
                env=environment,
                check=True,
                text=True,
                stdout=subprocess.PIPE if capture else None,
            ).stdout

        try:
            compose("up", "--build", "-d", "--wait")
            # Guard every store before any request that can initialize records.
            for store in ("backend", "store-guest"):
                identifier = compose("ps", "-q", store, capture=True).strip()
                container = json.loads(
                    subprocess.check_output(["docker", "inspect", identifier])
                )[0]
                assert (
                    container["Config"]["Labels"]["com.docker.compose.project"]
                    == "agora-e2e"
                )
                assert any(
                    m["Type"] == "tmpfs" and m["Destination"] == "/app/data"
                    for m in container["Mounts"]
                )
            request("/", user=None, status=401)
            request("/api/health", user=None, status=401)
            html, _ = request("/")
            assert b'type="module"' in html
            asset = re.search(rb'src="(/assets/[^\"]+)"', html)[1].decode()
            request(asset)
            request("/room/1")  # SPA deep links return the same build.
            request("/api/health")
            raw, _ = request("/api/health", user="guest")
            assert json.loads(raw)["ai_service"]["available"]
            subprocess.run(["node", "-"], input=BROWSER_CHECK, text=True, check=True)
            request("/", headers={"Host": "invalid.example"}, status=421)
            public = {
                "Host": PUBLIC,
                "X-Forwarded-Proto": "https",
                "Origin": f"https://{PUBLIC}",
            }
            request("/api/health", headers=public, status=403)
            # A real public factor flow, using ONLY the disposable guard's seeds.
            # Wait for its first fresh time step, as required by the existing policy.
            code_script = "import factors,time; print(max(0,(factors.started_step+1)*30-time.time())+1)"
            delay = float(
                compose(
                    "exec", "-T", "guard", "python", "-c", code_script, capture=True
                )
            )
            if delay > 0:
                time.sleep(min(delay, 31))
            code = compose(
                "exec",
                "-T",
                "guard",
                "python",
                "-c",
                "import factors,pyotp; print(pyotp.TOTP((factors.STORE/'grader.totp').read_text()).now())",
                capture=True,
            ).strip()
            _, reply = request(
                "/_access/verify",
                method="POST",
                body=urlencode({"code": code}),
                headers={**public, "Content-Type": "application/x-www-form-urlencoded"},
                status=303,
            )
            cookie = next(
                value.split(";", 1)[0]
                for key, value in reply.items()
                if key.lower() == "set-cookie"
            )
            authenticated = {**public, "Cookie": cookie}
            request("/api/health", headers=authenticated)
            request("/api/health", user="guest", headers=authenticated, status=403)
            scenario = None
            attempt = None
            try:
                data = {
                    "title": "React tunnel synthetic rehearsal",
                    "kind": "JOB_TERMS",
                    "counterpart": "Fictional manager",
                    "difficulty": "EASY",
                    "items": [
                        {
                            "name": "Salary",
                            "unit": "CURRENCY",
                            "direction": "MORE",
                            "start_value": 18000,
                            "target_value": 21000,
                            "walk_away_value": 19000,
                        }
                    ],
                }
                # Reject missing/foreign origins before any backend mutation.
                for origin in ("", "https://unrelated.example"):
                    request(
                        "/api/scenarios",
                        method="POST",
                        body=data,
                        headers={**authenticated, "Origin": origin},
                        status=403,
                    )
                raw, _ = request(
                    "/api/scenarios",
                    method="POST",
                    body=data,
                    headers=authenticated,
                    status=201,
                )
                scenario = json.loads(raw)["id"]
                raw, _ = request("/api/scenarios", user="guest")
                assert all(row["title"] != data["title"] for row in json.loads(raw))
                raw, _ = request(
                    f"/api/scenarios/{scenario}/attempts",
                    method="POST",
                    headers=authenticated,
                    status=201,
                )
                attempt = json.loads(raw)["id"]
                start = time.monotonic()
                raw, _ = request(
                    f"/api/attempts/{attempt}/rounds",
                    method="POST",
                    body={
                        "user_message": "I would like to discuss my salary based on the extra project I delivered."
                    },
                    headers=authenticated,
                    status=201,
                )
                assert json.loads(raw)["reply_source"] == "ai"
                print(
                    f"Authenticated public-origin local-model round: {time.monotonic() - start:.2f}s"
                )
                request(
                    f"/api/attempts/{attempt}/close",
                    method="POST",
                    body={"outcome": "NO_DEAL"},
                    headers=authenticated,
                )
                request(f"/api/attempts/{attempt}/outcome", headers=authenticated)
            finally:
                # Clean up through the local authenticated origin even if a public
                # session expires during a slow model call.
                if attempt is not None:
                    request(f"/api/attempts/{attempt}", method="DELETE", status=204)
                    print(f"Deleted synthetic attempt {attempt}.")
                if scenario is not None:
                    request(f"/api/scenarios/{scenario}", method="DELETE", status=204)
                    print(f"Deleted synthetic scenario {scenario}.")
            print(
                "React assets, deep links, API, public login, origin checks and guest isolation passed."
            )
        finally:
            compose("down", "-v", "--remove-orphans")


if __name__ == "__main__":
    main()
