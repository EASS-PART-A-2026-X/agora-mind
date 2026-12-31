"""Status refresh is fast enough to expose a handoff during a pending send."""

import httpx

from app import main


def test_health_observes_handoff_and_recovery_after_two_seconds(monkeypatch):
    clock = [100.0]
    body = {"model": "google:test", "model_configured": True}
    calls = []

    def answer(request):
        calls.append(request.url.path)
        return httpx.Response(200, json=body)

    real_client = httpx.Client
    transport = httpx.MockTransport(answer)
    monkeypatch.setattr(
        main.httpx, "Client", lambda **kw: real_client(transport=transport, **kw)
    )
    monkeypatch.setattr(main.time, "monotonic", lambda: clock[0])
    monkeypatch.setenv("AI_SERVICE_URL", "http://fake-ai")
    monkeypatch.setattr(main, "_ai_status_at", float("-inf"))
    monkeypatch.setattr(main, "_ai_status_value", {})
    assert main.ai_service_status()["reason"] == "ok"
    body["degraded"] = True
    clock[0] += 2.1
    assert main.ai_service_status()["reason"] == "local_fallback"
    body["degraded"] = False
    clock[0] += 1
    assert main.ai_service_status()["reason"] == "local_fallback"
    clock[0] += 1.1
    assert main.ai_service_status()["reason"] == "ok"
    assert len(calls) == 3
