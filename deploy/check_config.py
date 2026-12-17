"""Check the merged demo stack without Docker Engine, credentials or a network."""

import json
import os
import subprocess
from pathlib import Path


def config(*args: str, key: str = "", password: str = "placeholder"):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            os.devnull,
            "-p",
            "agora-demo",
            "-f",
            "compose.yaml",
            "-f",
            "deploy/compose.prod.yaml",
            *args,
            "config",
            "--no-env-resolution",
            "--format",
            "json",
        ],
        check=False,
        cwd=Path(__file__).resolve().parents[1],
        env={
            **os.environ,
            "COMPOSE_PROFILES": "",
            "AI_MODEL": "external",
            "POSTHOG_API_KEY": "developer",
            "DEMO_POSTHOG_API_KEY": key,
            "DEMO_PASSWORD_HASH": password,
            "DEMO_POSTHOG_HOST": "",
            "DEMO_HOST": "",
        },
        text=True,
        capture_output=True,
    )
    if not password:
        assert result.returncode and "DEMO_PASSWORD_HASH" in result.stderr
        return None
    result.check_returncode()
    return json.loads(result.stdout)


if __name__ == "__main__":
    config(password="")
    private = config()["services"]
    assert "tunnel" not in private
    shared = config("--profile", "quick", key="demo")
    assert shared["volumes"]["demo-data"]["name"] == "agora-demo_demo-data"
    services = shared["services"]
    assert set(services["tunnel"]["networks"]) == {"edge"}
    for stack, key in ((private, ""), (services, "demo")):
        assert [name for name, s in stack.items() if s.get("ports")] == ["gateway"]
        (port,) = stack["gateway"]["ports"]
        assert (port["host_ip"], str(port["published"])) == ("127.0.0.1", "8787")
        (data,) = stack["backend"]["volumes"]
        assert (data["source"], data["target"]) == ("demo-data", "/app/data")
        assert not any(s.get("env_file") for s in stack.values())
        assert stack["ai-service"]["environment"]["AI_MODEL"] == "offline"
        assert stack["ai-service"]["environment"]["AI_DAILY_REQUEST_LIMIT"] == "500"
        for app in ("frontend", "backend"):
            assert stack[app]["environment"]["POSTHOG_API_KEY"] == key
        assert stack["frontend"]["environment"]["AGORA_DEMO"] == "1"
    print("Demo isolation, credentials, analytics and tunnel defaults passed.")
