"""Rehearse the Render API image ONLY on its isolated tmpfs e2e port."""

import json
import subprocess
import time
import urllib.error
import urllib.request
import uuid

BASE = "http://localhost:8604"
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(path, method="GET", body=None, expected=200):
    request = urllib.request.Request(
        BASE + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Origin": BASE},
    )
    with HTTP.open(request, timeout=150) as response:
        if response.status != expected:
            raise AssertionError(f"Unexpected status {response.status}")
        return json.load(response) if response.status != 204 else None


def main():
    container = json.loads(
        subprocess.check_output(["docker", "inspect", "agora-e2e-web-api-demo-1"])
    )[0]
    if container["Config"]["Labels"]["com.docker.compose.project"] != "agora-e2e":
        raise RuntimeError("Refusing a non-test container")
    if not any(
        m["Type"] == "tmpfs" and m["Destination"] == "/app/data"
        for m in container["Mounts"]
    ):
        raise RuntimeError("Refusing a persistent database")
    if (
        container["HostConfig"]["NanoCpus"] != 100000000
        or container["HostConfig"]["Memory"] != 512 * 1024**2
    ):
        raise RuntimeError("Expected the Render rehearsal resource limits")
    call("/healthz")
    health = call("/api/health")
    if not health["ai_service"]["available"]:
        raise RuntimeError("Local model is not configured")
    scenario_id = None
    attempt_id = None
    try:
        s = call(
            "/api/scenarios",
            "POST",
            {
                "title": f"React Render e2e {uuid.uuid4().hex[:8]}",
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
            },
            201,
        )
        scenario_id = s["id"]
        attempt_id = call(
            f"/api/scenarios/{scenario_id}/attempts", "POST", expected=201
        )["id"]
        start = time.monotonic()
        r = call(
            f"/api/attempts/{attempt_id}/rounds",
            "POST",
            {
                "user_message": "I would like to discuss my salary based on the extra project I delivered."
            },
            201,
        )
        assert r["reply_source"] == "ai"
        print(
            f"Constrained Render image local-model round: {time.monotonic() - start:.3f}s"
        )
        call(f"/api/attempts/{attempt_id}/close", "POST", {"outcome": "NO_DEAL"})
        rows = call(f"/api/attempts/{attempt_id}/outcome")
        assert rows[0]["verdict"] == "NO_DEAL"
        print(
            "Render API image: health, create, try, local-model round, close and outcome passed."
        )
    finally:
        if attempt_id is not None:
            call(f"/api/attempts/{attempt_id}", "DELETE", expected=204)
            print(f"Deleted packaging test attempt {attempt_id}.")
        if scenario_id is not None:
            call(f"/api/scenarios/{scenario_id}", "DELETE", expected=204)
            print(f"Deleted packaging test scenario {scenario_id}.")


if __name__ == "__main__":
    main()
