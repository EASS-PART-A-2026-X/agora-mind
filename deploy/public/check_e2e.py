"""Public React demo rehearsal: no logins, real databases, cloud keys or tunnel."""

import http.client
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = "public-e2e.app.lhr.life"
ORIGIN = f"https://{PUBLIC}"


def request(path, method="GET", body=None, origin=ORIGIN, status=200):
    headers = {"Host": PUBLIC, "X-Forwarded-Proto": "https", "Origin": origin}
    if body is not None:
        body = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    connection = http.client.HTTPConnection("localhost", 8603, timeout=15)
    try:
        connection.request(method, path, body=body, headers=headers)
        result = connection.getresponse()
        content = result.read()
        assert result.status == status, (path, result.status, status)
        assert not result.getheader("WWW-Authenticate")
        assert not result.getheader("Content-Disposition")
        return content
    finally:
        connection.close()


def main():
    os.chdir(ROOT)
    if subprocess.check_output(
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            "label=com.docker.compose.project=agora-e2e",
        ]
    ).strip():
        raise SystemExit("Stop the existing agora-e2e stack before this rehearsal.")
    command = ["docker", "compose", "-p", "agora-e2e", "--env-file", os.devnull]
    for file in (
        "compose.yaml",
        "deploy/compose.prod.yaml",
        "compose.model.yaml",
        "deploy/compose.react.yaml",
        "deploy/compose.public.yaml",
        "compose.e2e.yaml",
        "deploy/public/compose.e2e.yaml",
    ):
        command.extend(["-f", file])
    environment = {
        **os.environ,
        "COMPOSE_PROFILES": "",
        "DEMO_PASSWORD_HASH": "unused-test-placeholder",
        "DEMO_EXTRA_LOGINS": "",
        "DEMO_HOST": "",
        "DEMO_POSTHOG_API_KEY": "",
        "DEMO_POSTHOG_HOST": "",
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
        identifier = compose("ps", "-q", "backend", capture=True).strip()
        container = json.loads(
            subprocess.check_output(["docker", "inspect", identifier])
        )[0]
        assert (
            container["Config"]["Labels"]["com.docker.compose.project"] == "agora-e2e"
        )
        assert any(
            m["Type"] == "tmpfs" and m["Destination"] == "/app/data"
            for m in container["Mounts"]
        )
        assert "guard" not in compose("ps", "--services", capture=True).splitlines()
        assert b'type="module"' in request("/")
        assert json.loads(request("/api/health"))["status"] == "ok"
        assert b'type="module"' in request("/room/1")
        scenario = None
        data = {
            "title": "Public React synthetic rehearsal",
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
        try:
            for origin in ("", "https://unrelated.example"):
                request("/api/scenarios", "POST", data, origin=origin, status=403)
            scenario = json.loads(request("/api/scenarios", "POST", data, status=201))[
                "id"
            ]
            assert (
                json.loads(request(f"/api/scenarios/{scenario}"))["title"]
                == data["title"]
            )
            browser = r"""
const {chromium, expect} = require('./frontend-web/node_modules/@playwright/test');
const {mkdirSync} = require('node:fs');
(async () => {
 const browser = await chromium.launch({headless:true});
 try {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [], downloads = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('download', d => downloads.push(d.suggestedFilename()));
  mkdirSync('frontend-web/test-results', {recursive:true});
  for (const [device,width,height] of [['desktop',1440,1000],['mobile',390,844]]) {
   await page.setViewportSize({width,height});
   const reply = await page.goto('http://localhost:8603/');
   if(reply.status() !== 200) throw Error('Public page did not return 200');
   await expect(page.getByRole('button',{name:'Show all examples',exact:true})).toBeVisible();
   await expect(page.locator('h1')).toContainText('What would you trade for more?');
   const health = await context.request.get('http://localhost:8603/api/health');
   if(health.status() !== 200) throw Error('Public API requires login');
   await page.screenshot({path:`frontend-web/test-results/public-${device}.png`,fullPage:true});
  }
  if(errors.length || downloads.length) throw Error(JSON.stringify({errors,downloads}));
  console.log('Fresh desktop/mobile browsers: direct React entry, API, no login or downloads.');
 } finally { await browser.close(); }
})().catch(e => {console.error(e); process.exitCode=1;});
"""
            subprocess.run(["node", "-"], input=browser, text=True, check=True)
        finally:
            if scenario is not None:
                request(f"/api/scenarios/{scenario}", "DELETE", status=204)
                print(f"Deleted synthetic public scenario {scenario}.")
        print(
            "Public-host reads, writes, origin checks and unauthenticated browser entry passed."
        )
    finally:
        compose("down", "-v", "--remove-orphans")


if __name__ == "__main__":
    main()
