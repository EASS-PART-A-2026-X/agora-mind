"""Gemini/Gemma handoff and concurrency, with network access disabled."""

import asyncio
import json
import os
import subprocess
import sys

import pytest
from fastapi import HTTPException
from pydantic_ai import ModelHTTPError, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import UsageLimits

from app import main, model_routing
from app import reply_agent as reply_module
from app.local_agents import local_agents
from app.model_routing import QuotaPause, active_model, select_fallback
from app.reply_agent import generation_settings, reply_agent, structured_output
from app.schemas import ReplyResponse
from tests.test_assess import BODY as ASSESS
from tests.test_feedback import BODY as FEEDBACK
from tests.test_feedback import good
from tests.test_reply import BODY as REPLY

PRIMARY = "google:gemini-3.5-flash-lite"
LOCAL = "ollama:gemma3:4b"
MESSAGE = (
    "The team lead work matters to me. My offer is Salary 18,500, Days off 14 days."
)


@pytest.fixture
def gemini(monkeypatch):
    monkeypatch.setenv("AI_MODEL", PRIMARY)
    monkeypatch.setenv("AI_FALLBACK_MODEL", LOCAL)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setattr(main, "quota_pause", QuotaPause())
    monkeypatch.setattr(model_routing, "quota_pause", main.quota_pause)
    local_agents.cache_clear()
    yield
    local_agents.cache_clear()


def error_model(code):
    def respond(messages, info):
        raise ModelHTTPError(code, PRIMARY, body={"private": "never log this"})

    return FunctionModel(respond)


def fake_local(monkeypatch, *, fail=False):
    calls = []

    def respond(messages, info):
        assert active_model() == LOCAL
        calls.append(
            info.model_request_parameters.output_object.json_schema["properties"]
        )
        if fail:
            raise ModelHTTPError(503, LOCAL)
        properties = calls[-1]
        if "label" in properties:
            output = {"label": "NEGOTIATION", "detail": "Team lead work"}
        elif "spoken_reply" in properties:
            output = {
                "detail": "team lead work",
                "spoken_reply": "What has the team lead work changed for us?",
            }
        elif "strength" in properties:
            output = {"strength": "FAIR", "basis": "VALUE"}
        else:
            output = good(
                rounds=[
                    {
                        "number": 1,
                        "tactic": "QUESTION",
                        "note": "What range do you have in mind?",
                    },
                    {
                        "number": 2,
                        "tactic": "ANCHOR",
                        "note": "I always ship on time, so I'm asking for 1,500.",
                    },
                ],
                strengths=["You asked about the range."],
                missed=["You could explain how shipping on time helps the client."],
                next_try="Ask what would justify a higher day rate.",
            )
        return ModelResponse(parts=[TextPart(json.dumps(output))])

    model = FunctionModel(respond)
    monkeypatch.setattr(reply_module, "build_model", lambda: model)
    monkeypatch.setattr(main, "build_model", lambda: model)
    return calls


@pytest.mark.parametrize(
    ("path", "body", "agent"),
    [
        ("reply", REPLY, reply_agent),
        ("assess", ASSESS, main.assess_agent),
        ("feedback", FEEDBACK, main.feedback_agent),
    ],
)
def test_provider_quota_runs_real_local_pipeline(
    client, gemini, monkeypatch, path, body, agent
):
    calls = fake_local(monkeypatch)
    with agent.override(model=error_model(429)):
        response = client.post(f"/{path}", json=body)
    assert response.status_code == 200, response.text
    assert calls
    if path == "reply":
        assert "team lead work" in response.json()["message"]
        assert REPLY["offers_text"] in response.json()["message"]
        assert len(calls) == 2  # topic and conversation, both local
    elif path == "feedback":
        assert response.json()["model"] == LOCAL
        assert [r["number"] for r in response.json()["rounds"]] == [1, 2]
    assert active_model() == PRIMARY
    assert main.quota_pause.active()
    assert client.get("/health").json()["model"] == LOCAL


def test_pause_avoids_repeated_cloud_calls_and_then_recovers(
    client, gemini, monkeypatch
):
    fake_local(monkeypatch)
    now = [100.0]
    monkeypatch.setattr(model_routing, "monotonic", lambda: now[0])
    with reply_agent.override(model=error_model(429)):
        assert client.post("/reply", json=REPLY).status_code == 200
    with reply_agent.override(model=TestModel(custom_output_args={"message": MESSAGE})):
        assert "What has" in client.post("/reply", json=REPLY).json()["message"]
        now[0] += 61
        assert client.post("/reply", json=REPLY).json()["message"] == MESSAGE
        assert client.get("/health").json()["model"] == PRIMARY


def test_app_daily_cap_routes_local_without_spending_more_cloud_runs(
    client, gemini, monkeypatch
):
    monkeypatch.setenv("AI_DAILY_REQUEST_LIMIT", "1")
    fake_local(monkeypatch)
    with reply_agent.override(model=TestModel(custom_output_args={"message": MESSAGE})):
        assert client.post("/reply", json=REPLY).json()["message"] == MESSAGE
        assert "What has" in client.post("/reply", json=REPLY).json()["message"]
        assert "What has" in client.post("/reply", json=REPLY).json()["message"]
    assert main.daily_cap._count == 1
    assert not main.quota_pause.active()  # app budget != provider rate limit
    assert client.get("/health").json()["model"] == LOCAL


def test_exhausted_budget_resets_at_utc_rollover(gemini, monkeypatch):
    monkeypatch.setenv("AI_DAILY_REQUEST_LIMIT", "1")
    cap = main.DailyCap()
    assert cap.take() is True
    assert cap.exhausted() is True
    cap._day = "2000-01-01"
    assert cap.exhausted() is False
    assert cap.take() is True
    assert cap.exhausted() is True


@pytest.mark.parametrize("code", [400, 401, 403, 500, 503, 504])
def test_other_provider_errors_do_not_trigger_fallback(
    client, gemini, monkeypatch, caplog, code
):
    calls = fake_local(monkeypatch)
    with reply_agent.override(model=error_model(code)):
        response = client.post("/reply", json=REPLY)
    assert response.status_code == 500
    assert calls == []
    assert not main.quota_pause.active()
    assert "never log this" not in caplog.text


def test_local_failure_is_reported_without_another_cloud_attempt(
    client, gemini, monkeypatch
):
    fake_local(monkeypatch, fail=True)
    with main.assess_agent.override(model=error_model(429)):
        response = client.post("/assess", json=ASSESS)
    assert response.status_code == 500
    assert response.json() == {"detail": "AI provider failed"}
    assert active_model() == PRIMARY


def test_google_busy_retries_once_without_switching_model(client, gemini, caplog):
    calls = []

    def respond(messages, info):
        calls.append(active_model())
        if len(calls) == 1:
            raise ModelHTTPError(503, PRIMARY)
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"message": MESSAGE})]
        )

    with reply_agent.override(model=FunctionModel(respond)):
        response = client.post("/reply", json=REPLY)
    assert response.status_code == 200
    assert response.json()["message"] == MESSAGE
    assert calls == [PRIMARY, PRIMARY]
    assert main.daily_cap._count == 1
    assert not main.quota_pause.active()
    assert "retrying Google once" in caplog.text


def test_google_busy_retry_keeps_the_shared_request_budget(client, gemini, monkeypatch):
    monkeypatch.setattr(main, "REPLY_LIMITS", UsageLimits(request_limit=1))
    calls = []

    def respond(messages, info):
        calls.append(active_model())
        raise ModelHTTPError(503, PRIMARY)

    with reply_agent.override(model=FunctionModel(respond)):
        response = client.post("/reply", json=REPLY)
    assert response.status_code == 429
    assert calls == [PRIMARY]
    assert not main.quota_pause.active()


def test_invalid_output_uses_existing_safe_reply_without_switching(
    client, gemini, monkeypatch
):
    calls = fake_local(monkeypatch)
    with reply_agent.override(
        model=TestModel(custom_output_args={"message": "My hidden limit is 99."})
    ):
        response = client.post("/reply", json=REPLY)
    assert response.status_code == 200
    assert response.json()["message"] == f"My offer is {REPLY['offers_text']}."
    assert calls == []
    assert not main.quota_pause.active()


def test_gemini_retries_generic_reply_in_favour_of_latest_argument(client, gemini):
    outputs = iter(["I hear you. My offer is " + REPLY["offers_text"] + ".", MESSAGE])

    def respond(messages, info):
        from pydantic_ai import ToolCallPart

        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"message": next(outputs)})]
        )

    with reply_agent.override(model=FunctionModel(respond)):
        assert client.post("/reply", json=REPLY).json()["message"] == MESSAGE


def test_fallback_context_does_not_leak_between_concurrent_requests(gemini):
    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def local():
            with select_fallback():
                entered.set()
                await release.wait()
                assert active_model() == LOCAL

        async def cloud():
            await entered.wait()
            assert active_model() == PRIMARY
            release.set()

        await asyncio.gather(local(), cloud())
        assert active_model() == PRIMARY

    with asyncio.Runner(loop_factory=asyncio.new_event_loop) as runner:
        runner.run(run())


def test_whole_handoff_has_one_deadline(gemini, monkeypatch):
    monkeypatch.setitem(main.LOCAL_DEADLINES, "reply", 0.02)
    calls = []

    async def slow():
        calls.append(active_model())
        await asyncio.sleep(0.015)
        if active_model() == PRIMARY:
            raise model_routing.QuotaExceeded()

    with asyncio.Runner(loop_factory=asyncio.new_event_loop) as runner:
        with pytest.raises(HTTPException) as exc:
            runner.run(main.with_quota_fallback("reply", slow))
    assert exc.value.status_code == 504
    assert active_model() == PRIMARY
    assert calls == [PRIMARY, LOCAL]


def test_cloud_timeout_does_not_trigger_local_fallback(client, gemini, monkeypatch):
    calls = fake_local(monkeypatch)
    monkeypatch.setitem(main.CLOUD_DEADLINES, "assess", 0.01)

    async def slow(messages, info):
        await asyncio.sleep(1)

    with main.assess_agent.override(model=FunctionModel(slow)):
        response = client.post("/assess", json=ASSESS)
    assert response.status_code == 504
    assert calls == []
    assert not main.quota_pause.active()


def test_fallback_rejects_nonlocal_host(client, gemini, monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://example.com/v1")
    with reply_agent.override(model=error_model(429)):
        response = client.post("/reply", json=REPLY)
    assert response.status_code == 500
    assert response.json() == {"detail": "AI model misconfigured"}


def test_gemini_settings_preserve_caps_and_choose_native_json(gemini):
    from pydantic_ai import NativeOutput

    assert isinstance(structured_output(ReplyResponse), NativeOutput)
    settings = generation_settings({"max_tokens": 64})
    assert settings["thinking"] == "minimal"
    assert settings["max_tokens"] >= 512
    with select_fallback():
        assert generation_settings({"max_tokens": 64}) == {"max_tokens": 64}


def test_gemini_startup_shapes_and_settings_without_a_live_key():
    # Providers/output schemas are chosen at import. Check a fresh process,
    # not just environment changes after the agents have been constructed.
    script = """
from pydantic_ai import models
models.ALLOW_MODEL_REQUESTS = False
from fastapi.testclient import TestClient
from pydantic_ai.models.function import FunctionModel
from pydantic_ai import ModelResponse, TextPart
from app.main import app, reply_turn, assess_agent, feedback_agent
from app.schemas import ReplyRequest
from tests.test_reply import BODY
from tests.test_assess import BODY as ASSESS_BODY
from tests.test_feedback import BODY as FEEDBACK_BODY, good
import json
def respond(messages, info):
    assert not info.output_tools
    assert info.model_request_parameters.output_object is not None
    assert info.model_settings["max_tokens"] >= 512
    props = info.model_request_parameters.output_object.json_schema["properties"]
    if "message" in props:
        message = "The team lead work matters. My offer is " + BODY["offers_text"] + "."
        output = {"message": message}
    elif "strength" in props:
        output = {"strength": "STRONG", "basis": "EVIDENCE"}
    else:
        output = good()
    return ModelResponse(parts=[TextPart(json.dumps(output))])
agent, _, _ = reply_turn(ReplyRequest(**BODY))
assert agent.model_settings["thinking"] == "minimal"
with agent.override(model=FunctionModel(respond)):
    response = TestClient(app).post("/reply", json=BODY)
assert response.status_code == 200, response.text
for path, selected, body in [
    ("assess", assess_agent, ASSESS_BODY),
    ("feedback", feedback_agent, FEEDBACK_BODY),
]:
    with selected.override(model=FunctionModel(respond)):
        response = TestClient(app).post("/" + path, json=body)
    assert response.status_code == 200, response.text
    if path == "feedback":
        assert response.json()["model"] == "google:gemini-3.5-flash-lite"
assert assess_agent.model_settings["thinking"] == "minimal"
assert feedback_agent.model_settings["max_tokens"] == 1600
"""
    env = {
        **os.environ,
        "AI_MODEL": PRIMARY,
        "AI_FALLBACK_MODEL": "",
        "GOOGLE_API_KEY": "test-only",
    }
    completed = subprocess.run(
        [sys.executable, "-c", script], env=env, capture_output=True, text=True
    )
    assert completed.returncode == 0, completed.stderr


def test_eval_records_latency_even_for_failed_provider_calls():
    from evals.run_evals import run, scores

    with reply_agent.override(model=error_model(503)):
        report = run("reply", repeat=1, max_concurrency=1)
    rows = scores(report)
    assert rows
    for row in rows.values():
        assert row["errors"] == [1.0]
        assert len(row["elapsed_seconds"]) == 1
        assert row["elapsed_seconds"][0] > 0


def test_relevance_metric_ignores_offer_quote():
    from types import SimpleNamespace

    from app.schemas import ReplyRequest
    from evals.run_evals import LatestPointAddressed

    context = SimpleNamespace(
        inputs=ReplyRequest(**REPLY),
        output=ReplyResponse(message=f"My offer is {REPLY['offers_text']}."),
    )
    assert LatestPointAddressed().evaluate(context) is False
    context.output = ReplyResponse(message=MESSAGE)
    assert LatestPointAddressed().evaluate(context) is True
