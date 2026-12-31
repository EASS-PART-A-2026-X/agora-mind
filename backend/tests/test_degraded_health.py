"""Pass the handoff status to the UI without guessing from a model name."""

import httpx
import pytest

from app import main


@pytest.mark.parametrize("degraded", [None, False, True, "true"])
def test_health_reports_local_handoff_reason(monkeypatch, degraded):
    body = {"model": "ollama:gemma3:4b", "model_configured": True}
    if degraded is not None:
        body["degraded"] = degraded
    real_client = httpx.Client
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))
    monkeypatch.setattr(
        main.httpx, "Client", lambda **kw: real_client(transport=transport, **kw)
    )
    monkeypatch.setenv("AI_SERVICE_URL", "http://fake-ai")
    monkeypatch.setattr(main, "_ai_status_at", float("-inf"))
    monkeypatch.setattr(main, "_ai_status_value", {})
    result = main.ai_service_status()
    assert result["available"] is True
    assert result["model"] == "ollama:gemma3:4b"
    assert result["reason"] == ("local_fallback" if degraded is True else "ok")
