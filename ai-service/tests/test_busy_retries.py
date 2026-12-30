"""Demo retry policy: transient overload recovers before using local Gemma."""

import asyncio
import json

import pytest
from pydantic_ai import ModelHTTPError, ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import UsageLimits

from app import main, model_routing
from app.model_routing import active_model, busy_retries
from app.reply_agent import reply_agent
from tests.test_busy_fallback import overload_mode  # noqa: F401
from tests.test_feedback import good
from tests.test_gemini_routing import (
    ASSESS,
    FEEDBACK,
    MESSAGE,
    PRIMARY,
    REPLY,
    fake_local,
)


@pytest.fixture(autouse=True)
def retry_mode(request, monkeypatch):
    request.getfixturevalue("overload_mode")
    monkeypatch.setenv("AI_BUSY_RETRIES", "2")
    waits = []

    async def sleep(delay):
        waits.append(delay)

    monkeypatch.setattr(model_routing.asyncio, "sleep", sleep)
    return waits


CASES = [
    ("reply", REPLY, reply_agent, {"message": MESSAGE}),
    ("assess", ASSESS, main.assess_agent, {"strength": "FAIR", "basis": "VALUE"}),
    ("feedback", FEEDBACK, main.feedback_agent, good()),
]


@pytest.mark.parametrize(("path", "body", "agent", "answer"), CASES)
@pytest.mark.parametrize("failures", [1, 2])
def test_retry_recovers_on_google_without_handoff_or_cooldown(
    client, monkeypatch, retry_mode, caplog, path, body, agent, answer, failures
):
    local = fake_local(monkeypatch)
    calls = []

    def respond(messages, info):
        calls.append(active_model())
        if len(calls) <= failures:
            raise ModelHTTPError(503, PRIMARY)
        return ModelResponse(parts=[TextPart(json.dumps(answer))])

    with agent.override(model=FunctionModel(respond)):
        response = client.post(f"/{path}", json=body)
    assert response.status_code == 200, response.text
    assert calls == [PRIMARY] * (failures + 1)
    assert local == []
    assert not main.busy_pause.active()
    assert len(retry_mode) == failures
    assert 0.35 <= retry_mode[0] <= 0.45
    if failures == 2:
        assert 0.75 <= retry_mode[1] <= 0.85
    assert main.daily_cap._count == 1


@pytest.mark.parametrize(("path", "body", "agent", "answer"), CASES)
def test_persistent_overload_hands_off_only_after_three_attempts(
    client, monkeypatch, retry_mode, caplog, path, body, agent, answer
):
    local = fake_local(monkeypatch)
    calls = []

    def respond(messages, info):
        calls.append(active_model())
        raise ModelHTTPError(
            503,
            PRIMARY,
            body={"error": {"message": "High demand. private-marker"}},
        )

    with agent.override(model=FunctionModel(respond)):
        assert client.post(f"/{path}", json=body).status_code == 200
        assert client.post(f"/{path}", json=body).status_code == 200
    assert calls == [PRIMARY] * 3
    assert len(retry_mode) == 2
    assert local
    assert main.busy_pause.active()
    assert not main.quota_pause.active()
    assert "reason=high_demand" in caplog.text
    assert "attempt=3 status=503" in caplog.text
    assert "private-marker" not in caplog.text


@pytest.mark.parametrize("code", [400, 401, 403, 429, 500, 504])
def test_retries_only_apply_to_google_503(client, monkeypatch, retry_mode, code):
    local = fake_local(monkeypatch)
    calls = []

    def respond(messages, info):
        calls.append(active_model())
        raise ModelHTTPError(code, PRIMARY)

    with main.assess_agent.override(model=FunctionModel(respond)):
        response = client.post("/assess", json=ASSESS)
    assert calls == [PRIMARY]
    assert retry_mode == []
    assert bool(local) == (code == 429)
    assert response.status_code == (200 if code == 429 else 500)


def test_retry_budget_is_shared_with_validation_calls(client, monkeypatch, retry_mode):
    monkeypatch.setattr(main, "ASSESS_LIMITS", UsageLimits(request_limit=1))
    local = fake_local(monkeypatch)
    calls = []

    def respond(messages, info):
        calls.append(active_model())
        raise ModelHTTPError(503, PRIMARY)

    with main.assess_agent.override(model=FunctionModel(respond)):
        response = client.post("/assess", json=ASSESS)
    assert response.status_code == 429
    assert calls == [PRIMARY]
    assert local == []
    assert not main.busy_pause.active()


def test_backoff_still_obeys_the_single_cloud_deadline(client, monkeypatch, retry_mode):
    monkeypatch.setitem(main.CLOUD_DEADLINES, "assess", 0.02)
    local = fake_local(monkeypatch)
    calls = []

    async def block(delay):
        # Wait for cancellation without using the monkeypatched sleep.
        await asyncio.Event().wait()

    monkeypatch.setattr(model_routing.asyncio, "sleep", block)

    def respond(messages, info):
        calls.append(active_model())
        raise ModelHTTPError(503, PRIMARY)

    with main.assess_agent.override(model=FunctionModel(respond)):
        response = client.post("/assess", json=ASSESS)
    assert response.status_code == 504
    assert calls == [PRIMARY]
    assert local == []
    assert not main.busy_pause.active()


@pytest.mark.parametrize(("setting", "expected"), [("-2", 0), ("9", 2), ("bad", 0)])
def test_retry_configuration_is_bounded(monkeypatch, setting, expected):
    monkeypatch.setenv("AI_BUSY_RETRIES", setting)
    assert busy_retries() == expected
