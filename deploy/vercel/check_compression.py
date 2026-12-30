"""Read-only checks against the guarded, isolated fault-injection stack."""

import gzip
import http.client
import json
import subprocess
import sys

container = json.loads(
    subprocess.check_output(["docker", "inspect", "agora-e2e-backend-1"])
)[0]
if container["Config"]["Labels"][
    "com.docker.compose.project"
] != "agora-e2e" or not any(
    m["Type"] == "tmpfs" and m["Destination"] == "/app/data"
    for m in container["Mounts"]
):
    raise SystemExit("Refusing a persistent or non-e2e database")

connection = http.client.HTTPConnection("localhost", 8603, timeout=10)
try:
    connection.request(
        "GET", "/api/scenarios?limit=100", headers={"Accept-Encoding": "gzip"}
    )
    response = connection.getresponse()
    encoded = response.read()
    assert response.status == 200
    assert response.getheader("Content-Encoding") == "gzip"
    decoded = gzip.decompress(encoded)
    assert isinstance(json.loads(decoded), list)
    assert len(encoded) < len(decoded)
    print(f"Temporary scenario JSON: {len(decoded)} -> {len(encoded)} bytes with gzip.")
    if sys.argv[1:] == ["--overload"]:
        connection.request("GET", "/api/health")
        response = connection.getresponse()
        assert response.status == 200
        health = json.loads(response.read())
        assert health["ai_service"]["model"] == "ollama:ai/gemma3-qat:4B"
        print("Fault-injected Google overload selected real local Gemma.")
finally:
    connection.close()
