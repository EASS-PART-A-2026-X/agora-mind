"""Read-only proof of bounded cloud retries in the isolated overload drill."""

import json
import re
import subprocess

name = "agora-e2e-ai-service-1"
container = json.loads(subprocess.check_output(["docker", "inspect", name]))[0]
assert container["Config"]["Labels"]["com.docker.compose.project"] == "agora-e2e"
logs = subprocess.run(
    ["docker", "logs", name], capture_output=True, text=True, check=True
)
lines = logs.stdout + logs.stderr
attempts = re.findall(
    r"reply provider_attempt: model=google:gemini-3\.5-flash-lite "
    r"attempt=(\d+) status=(\d+)",
    lines,
)
assert attempts == [("1", "503"), ("2", "503"), ("3", "503")], attempts
assert "reply switching to local model: Google overloaded" in lines
assert re.search(
    r"reply provider_attempt: model=ollama:ai/gemma3-qat:4B attempt=1 status=200",
    lines,
)
print("Confirmed exactly three Gemini 503 attempts, then successful real Gemma reply.")
