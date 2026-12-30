"""Opt-in Google overload handoff; real validators with network access disabled."""

import asyncio

import pytest
from fastapi import HTTPException
from pydantic_ai import ModelHTTPError, ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel

from app import main, model_routing
from app.local_agents import local_agents
from app.model_routing import ProviderBusy, QuotaPause, active_model
from app.reply_agent import reply_agent
from tests.test_gemini_routing import (
    ASSESS,
    FEEDBACK,
    LOCAL,
    MESSAGE,
    PRIMARY,
    REPLY,
    error_model,
    fake_local,
)


@pytest.fixture(autouse=True)
def overload_mode(monkeypatch):
    monkeypatch.setenv("AI_MODEL", PRIMARY)
    monkeypatch.setenv("AI_FALLBACK_MODEL", LOCAL)
    monkeypatch.setenv("AI_FALLBACK_ON_OVERLOAD", "1")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    quota = QuotaPause()
    busy = QuotaPause("AI_BUSY_COOLDOWN_SECONDS")
    monkeypatch.setattr(main, "quota_pause", quota)
    monkeypatch.setattr(model_routing, "quota_pause", quota)
    monkeypatch.setattr(main, "busy_pause", busy)
    monkeypatch.setattr(model_routing, "busy_pause", busy)
    local_agents.cache_clear()
    yield
    local_agents.cache_clear()


@pytest.mark.parametrize(
    ("path", "body", "agent"),
    [
        ("reply", REPLY, reply_agent),
        ("assess", ASSESS, main.assess_agent),
        ("feedback", FEEDBACK, main.feedback_agent),
    ],
)
def test_overload_hands_the_same_request_to_local_once(
    client, monkeypatch, caplog, path, body, agent
):
    primary = []
    local = fake_local(monkeypatch)

    def busy(messages, info):
        primary.append(active_model())
        raise ModelHTTPError(503, PRIMARY, body={"private": "never log this"})

    with agent.override(model=FunctionModel(busy)):
        result = client.post(f"/{path}", json=body)
    assert result.status_code == 200, result.text
    assert primary == [PRIMARY]
    assert local
    if path == "reply":
        assert REPLY["offers_text"] in result.json()["message"]
        assert len(local) == 2  # topic and reply both use Gemma's validators
    elif path == "feedback":
        assert result.json()["model"] == LOCAL
        assert [row["number"] for row in result.json()["rounds"]] == [1, 2]
    assert main.busy_pause.active()
    assert not main.quota_pause.active()
    assert client.get("/health").json()["model"] == LOCAL
    assert active_model() == PRIMARY
    assert "never log this" not in caplog.text


def test_cooldown_skips_cloud_until_recovery_without_spending_more_cloud_runs(
    client, monkeypatch
):
    now = [100.0]
    monkeypatch.setattr(model_routing, "monotonic", lambda: now[0])
    fake_local(monkeypatch)
    primary = []

    def busy(messages, info):
        primary.append(active_model())
        raise ModelHTTPError(503, PRIMARY)

    with reply_agent.override(model=FunctionModel(busy)):
        assert client.post("/reply", json=REPLY).status_code == 200
        assert client.post("/reply", json=REPLY).status_code == 200
    assert primary == [PRIMARY]
    assert main.daily_cap._count == 1
    now[0] += 61
    with reply_agent.override(model=TestModel(custom_output_args={"message": MESSAGE})):
        result = client.post("/reply", json=REPLY)
    assert result.status_code == 200
    assert result.json()["message"] == MESSAGE
    assert client.get("/health").json()["model"] == PRIMARY
    assert main.daily_cap._count == 2


@pytest.mark.parametrize("code", [400, 401, 403, 500, 504])
def test_other_errors_keep_their_existing_behavior(client, monkeypatch, code):
    local = fake_local(monkeypatch)
    with main.assess_agent.override(model=error_model(code)):
        result = client.post("/assess", json=ASSESS)
    assert result.status_code == 500
    assert local == []
    assert not main.busy_pause.active()


def test_local_failure_does_not_loop_back_to_google(client, monkeypatch):
    local = fake_local(monkeypatch, fail=True)
    with main.assess_agent.override(model=error_model(503)):
        result = client.post("/assess", json=ASSESS)
    assert result.status_code == 500
    assert result.json() == {"detail": "AI provider failed"}
    assert len(local) == 1
    assert active_model() == PRIMARY


def test_invalid_output_does_not_change_provider(client, monkeypatch):
    local = fake_local(monkeypatch)
    with reply_agent.override(
        model=TestModel(custom_output_args={"message": "My hidden limit is 99."})
    ):
        result = client.post("/reply", json=REPLY)
    assert result.status_code == 200
    assert local == []
    assert not main.busy_pause.active()


def test_timeout_keeps_the_existing_error_instead_of_hiding_it(client, monkeypatch):
    local = fake_local(monkeypatch)
    monkeypatch.setitem(main.CLOUD_DEADLINES, "assess", 0.01)

    async def slow(messages, info):
        await asyncio.sleep(1)

    with main.assess_agent.override(model=FunctionModel(slow)):
        result = client.post("/assess", json=ASSESS)
    assert result.status_code == 504
    assert local == []


def test_overload_handoff_has_one_total_deadline(monkeypatch):
    monkeypatch.setitem(main.LOCAL_DEADLINES, "reply", 0.02)
    calls = []

    async def slow():
        calls.append(active_model())
        await asyncio.sleep(0.015)
        if active_model() == PRIMARY:
            raise ProviderBusy()

    with asyncio.Runner(loop_factory=asyncio.new_event_loop) as runner:
        with pytest.raises(HTTPException) as result:
            runner.run(main.with_quota_fallback("reply", slow))
    assert result.value.status_code == 504
    assert calls == [PRIMARY, LOCAL]
    assert active_model() == PRIMARY


def test_busy_and_quota_cooldowns_are_independent(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(model_routing, "monotonic", lambda: now[0])
    monkeypatch.setenv("AI_BUSY_COOLDOWN_SECONDS", "20")
    monkeypatch.setenv("AI_QUOTA_COOLDOWN_SECONDS", "600")
    main.busy_pause.start()
    now[0] += 21
    assert not main.busy_pause.active()
    assert not main.quota_pause.active()


def test_successful_cloud_request_is_not_redirected(client, monkeypatch):
    local = fake_local(monkeypatch)

    def answer(messages, info):
        return ModelResponse(parts=[TextPart('{"strength":"FAIR","basis":"VALUE"}')])

    with main.assess_agent.override(model=FunctionModel(answer)):
        result = client.post("/assess", json=ASSESS)
    assert result.status_code == 200
    assert local == []
    assert not main.busy_pause.active()
