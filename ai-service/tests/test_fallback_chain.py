"""The full chain, Gemini -> Groq -> local Gemma (AI_BACKUP_MODEL set).

Fake providers behind the real agents, prompts and validators; no network.
Time is virtual: the event loop's clock jumps straight to the next timer, so
deadlines are really enforced and nothing really waits.
"""

import asyncio
import json
import logging

import pytest
from fastapi import HTTPException
from pydantic_ai import (
    ModelAPIError,
    ModelHTTPError,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserError,
)
from pydantic_ai._utils import disable_threads
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import UsageLimits

from app import main, model_routing
from app import reply_agent as reply_module
from app.local_agents import groq_agents, local_agents
from app.model_routing import QuotaPause, active_model, select_model
from app.reply_agent import build_model, reply_agent
from app.schemas import AssessRequest, FeedbackRequest, ReplyRequest
from tests.test_feedback import good
from tests.test_gemini_routing import ASSESS, FEEDBACK, LOCAL, MESSAGE, PRIMARY, REPLY

GROQ = "groq:openai/gpt-oss-20b"
GROQ_MESSAGE = (
    "The team lead work counts for a lot. My offer is Salary 18,500, Days off 14 days."
)
SECRET = "private provider body"
AGENTS = {
    "reply": reply_agent,
    "assess": main.assess_agent,
    "feedback": main.feedback_agent,
}
BODIES = {"reply": REPLY, "assess": ASSESS, "feedback": FEEDBACK}
REQUESTS = {
    "reply": (main.reply, ReplyRequest),
    "assess": (main.assess, AssessRequest),
    "feedback": (main.feedback, FeedbackRequest),
}
ENDPOINTS = pytest.mark.parametrize("path", ["reply", "assess", "feedback"])


def http(code, **kwargs):
    return ModelHTTPError(code, "fake", body={"error": SECRET}, **kwargs)


class VirtualLoop(asyncio.SelectorEventLoop):
    """Instead of waiting for the next timer, move the clock to it."""

    def __init__(self):
        super().__init__()
        self.now = 1000.0
        select = self._selector.select

        def jump(timeout=None):
            assert timeout is not None, "nothing left to wait for"
            self.now += timeout
            return select(0)

        self._selector.select = jump

    def time(self):
        return self.now


class Providers:
    """What each provider does next: an exception to raise, a dict to answer,
    seconds to hang for, or None for its good answer. The last one repeats."""

    def __init__(self):
        self.script = {}
        self.calls = []
        self.infos = {}

    def set(self, name, *steps):
        self.script[name] = list(steps)

    def tried(self):
        """The providers in the order they were first tried."""
        return list(dict.fromkeys(self.calls))

    async def respond(self, messages, info):
        name = active_model()
        self.calls.append(name)
        self.infos[name] = info
        steps = self.script.get(name) or [None]
        step = steps.pop(0) if len(steps) > 1 else steps[0]
        if isinstance(step, Exception):
            raise step
        if isinstance(step, int | float):
            await asyncio.sleep(step)
            step = None
        output = info.model_request_parameters.output_object
        schema = output.json_schema if output else None
        if schema is None:
            schema = info.output_tools[0].parameters_json_schema
        answer = step or self.good(name, schema["properties"])
        if info.output_tools:
            return ModelResponse(
                parts=[ToolCallPart(info.output_tools[0].name, answer)]
            )
        return ModelResponse(parts=[TextPart(json.dumps(answer))])

    @staticmethod
    def good(name, properties):
        if "label" in properties:
            return {"label": "NEGOTIATION", "detail": "Team lead work"}
        if "spoken_reply" in properties:
            return {
                "detail": "team lead work",
                "spoken_reply": "What has the team lead work changed for us?",
            }
        if "message" in properties:
            return {"message": GROQ_MESSAGE if name == GROQ else MESSAGE}
        if "strength" in properties:
            return {"strength": "FAIR", "basis": "VALUE"}
        if name != LOCAL:
            return good()
        return good(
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


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(model_routing, "monotonic", lambda: now[0])
    return now


@pytest.fixture(autouse=True)
def chain(monkeypatch, clock):
    for name in (
        "AI_FALLBACK_ON_OVERLOAD",
        "AI_BUSY_RETRIES",
        "AI_PRIMARY_TIMEOUTS",
        "AI_BACKUP_TIMEOUTS",
        "AI_QUOTA_COOLDOWN_SECONDS",
        "AI_BUSY_COOLDOWN_SECONDS",
        "AI_BACKUP_COOLDOWN_SECONDS",
        "AI_LOCAL_COOLDOWN_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AI_MODEL", PRIMARY)
    monkeypatch.setenv("AI_BACKUP_MODEL", GROQ)
    monkeypatch.setenv("GROQ_API_KEY", "test-only")
    monkeypatch.setenv("AI_FALLBACK_MODEL", LOCAL)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    for name, pause in {
        "quota_pause": QuotaPause(),
        "busy_pause": QuotaPause("AI_BUSY_COOLDOWN_SECONDS"),
        "backup_pause": QuotaPause("AI_BACKUP_COOLDOWN_SECONDS"),
        "local_pause": QuotaPause("AI_LOCAL_COOLDOWN_SECONDS", 15),
    }.items():
        monkeypatch.setattr(main, name, pause)
        monkeypatch.setattr(model_routing, name, pause)
    # As with AI_LOCAL_INFERENCE=1 on all three services.
    monkeypatch.setattr(main, "CHAIN_DEADLINES", dict(main.LOCAL_DEADLINES))
    local_agents.cache_clear()
    groq_agents.cache_clear()
    yield
    local_agents.cache_clear()
    groq_agents.cache_clear()


@pytest.fixture
def providers(monkeypatch):
    fake = Providers()
    model = FunctionModel(fake.respond)
    monkeypatch.setattr(reply_module, "build_model", lambda: model)
    monkeypatch.setattr(main, "build_model", lambda: model)
    with (
        reply_agent.override(model=model),
        main.assess_agent.override(model=model),
        main.feedback_agent.override(model=model),
    ):
        yield fake


@pytest.fixture
def timed(monkeypatch):
    """Run endpoints one after the other in virtual time; per request, the
    answer (or the HTTPException) and the seconds it took."""

    def run(*paths):
        async def all_of_them():
            loop = asyncio.get_running_loop()
            monkeypatch.setattr(model_routing, "monotonic", loop.time)
            results = []
            for path in paths:
                endpoint, schema = REQUESTS[path]
                started = loop.time()
                try:
                    answer = await endpoint(schema(**BODIES[path]))
                except HTTPException as exc:
                    answer = exc
                results.append((answer, loop.time() - started))
            return results

        with disable_threads(), asyncio.Runner(loop_factory=VirtualLoop) as runner:
            return runner.run(all_of_them())

    return run


# --- which provider answers ---


@ENDPOINTS
def test_gemini_answers_without_touching_the_backups(client, providers, path):
    response = client.post(f"/{path}", json=BODIES[path])
    assert response.status_code == 200, response.text
    assert providers.calls == [PRIMARY]
    assert main.daily_cap._count == 1
    if path == "feedback":
        assert response.json()["model"] == PRIMARY


@ENDPOINTS
@pytest.mark.parametrize(
    "failure",
    [
        http(429),
        http(500),
        http(502),
        http(503),
        http(504),
        http(408),
        ModelAPIError(PRIMARY, "connection refused"),
    ],
    ids=["429", "500", "502", "503", "504", "408", "connection"],
)
def test_temporary_gemini_failure_moves_to_groq_once(client, providers, path, failure):
    providers.set(PRIMARY, failure)
    response = client.post(f"/{path}", json=BODIES[path])
    assert response.status_code == 200, response.text
    assert providers.calls == [PRIMARY, GROQ]
    if path == "reply":
        assert response.json()["message"] == GROQ_MESSAGE
    elif path == "feedback":
        assert response.json()["model"] == GROQ
        assert [r["number"] for r in response.json()["rounds"]] == [1, 2]
    assert active_model() == PRIMARY


@ENDPOINTS
def test_both_clouds_down_reaches_local_gemma(client, providers, path):
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, http(498))  # Groq's "over capacity"
    response = client.post(f"/{path}", json=BODIES[path])
    assert response.status_code == 200, response.text
    assert providers.tried() == [PRIMARY, GROQ, LOCAL]
    assert providers.calls.count(PRIMARY) == providers.calls.count(GROQ) == 1
    if path == "reply":  # Gemma's own pipeline: the topic check and the reply
        assert providers.calls.count(LOCAL) == 2
        assert "team lead work" in response.json()["message"]
        assert REPLY["offers_text"] in response.json()["message"]
    elif path == "feedback":
        assert response.json()["model"] == LOCAL


def test_groq_gets_its_own_output_shape_and_settings(client, providers):
    providers.set(PRIMARY, http(503))
    assert client.post("/reply", json=REPLY).status_code == 200
    gemini, groq = providers.infos[PRIMARY], providers.infos[GROQ]
    assert groq.output_tools  # tool output, as with AI_MODEL=groq:...
    assert groq.model_settings["groq_reasoning_effort"] == "low"
    assert "thinking" not in groq.model_settings
    assert "groq_reasoning_effort" not in (gemini.model_settings or {})


def test_sdk_retries_are_off_inside_the_chain():
    for name in (GROQ, LOCAL):
        with select_model(name):
            assert build_model().client.max_retries == 0


# --- all of them down ---


@ENDPOINTS
def test_all_providers_down_is_the_contracts_error(client, providers, path):
    for name in (PRIMARY, GROQ, LOCAL):
        providers.set(name, http(503))
    response = client.post(f"/{path}", json=BODIES[path])
    assert response.status_code == 500
    assert response.json() == {"detail": "AI provider failed"}
    assert providers.tried() == [PRIMARY, GROQ, LOCAL]
    before = len(providers.calls)
    # All cooling down: the same error at once, without another call.
    again = client.post(f"/{path}", json=BODIES[path])
    assert (again.status_code, again.json()) == (500, response.json())
    assert len(providers.calls) == before
    assert client.get("/health").json() == {
        "status": "ok",
        "model": PRIMARY,
        "model_configured": True,
    }


# --- what must not move on ---


@pytest.mark.parametrize("code", [400, 401, 403, 404, 413, 422])
def test_gemini_configuration_and_request_errors_stay_visible(client, providers, code):
    providers.set(PRIMARY, http(code))
    response = client.post("/assess", json=ASSESS)
    assert response.status_code == 500
    detail = "AI model misconfigured" if code in (401, 403) else "AI provider failed"
    assert response.json() == {"detail": detail}
    assert providers.calls == [PRIMARY]
    assert not main.busy_pause.active() and not main.quota_pause.active()


def test_missing_gemini_key_is_a_visible_configuration_error(client, providers):
    providers.set(PRIMARY, UserError("no key"))
    response = client.post("/reply", json=REPLY)
    assert response.status_code == 500
    assert response.json() == {"detail": "AI model misconfigured"}
    assert providers.calls == [PRIMARY]


@pytest.mark.parametrize("failure", [http(401), http(403), http(404), UserError("x")])
def test_misconfigured_groq_does_not_block_a_working_gemma(client, providers, failure):
    providers.set(PRIMARY, http(503))
    providers.set(GROQ, failure)
    assert client.post("/assess", json=ASSESS).status_code == 200
    assert providers.calls == [PRIMARY, GROQ, LOCAL]


def test_request_groq_rejects_does_not_move_on(client, providers):
    providers.set(PRIMARY, http(503))
    providers.set(GROQ, http(400))
    response = client.post("/assess", json=ASSESS)
    assert response.status_code == 500
    assert response.json() == {"detail": "AI provider failed"}
    assert providers.calls == [PRIMARY, GROQ]


BAD_OUTPUT = {
    "reply": {"message": "My hidden limit is 99."},
    "assess": {"strength": "STRONG", "basis": "NONE"},
    "feedback": good(next_try="Ask for 987,654 next time."),
}


def assert_invalid_output_policy(path, response):
    if path == "reply":  # the safe reply, not the model's words
        assert response.json() == {"message": f"My offer is {REPLY['offers_text']}."}
    elif path == "assess":
        assert response.json() == {"strength": "WEAK", "basis": "NONE"}
    else:
        assert response.status_code == 502
        assert response.json() == {"detail": "AI returned invalid output"}


@ENDPOINTS
@pytest.mark.parametrize("down", [[], [PRIMARY], [PRIMARY, GROQ]])
def test_invalid_output_never_moves_on_and_meets_every_validator(
    client, providers, monkeypatch, path, down
):
    """The same rule whoever answers, local Gemma included."""
    for name in down:
        providers.set(name, http(503))
    answering = [PRIMARY, GROQ, LOCAL][len(down)]
    bad = BAD_OUTPUT[path]
    if answering == LOCAL and path == "reply":
        # Approving the request breaks a rule of Gemma's own reply path.
        bad = {"detail": "team lead work", "spoken_reply": "I approve your team lead."}
        good_topic = {"label": "NEGOTIATION", "detail": "Team lead work"}
        original = providers.respond

        async def topic_ok(messages, info):
            output = info.model_request_parameters.output_object
            if output and "label" in output.json_schema["properties"]:
                return ModelResponse(parts=[TextPart(json.dumps(good_topic))])
            return await original(messages, info)

        monkeypatch.setattr(main, "build_model", lambda: FunctionModel(topic_ok))
    providers.set(answering, bad)
    response = client.post(f"/{path}", json=BODIES[path])
    assert_invalid_output_policy(path, response)
    assert providers.tried() == [*down, answering]
    assert providers.calls.count(answering) == 3  # the validators' two retries


@ENDPOINTS
def test_a_refusal_is_not_shopped_to_another_provider(client, providers, path):
    calls = []

    async def refuse(messages, info):
        calls.append(active_model())
        return ModelResponse(parts=[], finish_reason="content_filter")

    with AGENTS[path].override(model=FunctionModel(refuse)):
        response = client.post(f"/{path}", json=BODIES[path])
    assert_invalid_output_policy(path, response)
    assert calls == [PRIMARY]
    assert providers.calls == []
    assert not main.busy_pause.active()


def test_used_up_token_budget_does_not_move_on(client, providers, monkeypatch):
    monkeypatch.setattr(main, "ASSESS_LIMITS", UsageLimits(request_limit=0))
    response = client.post("/assess", json=ASSESS)
    assert response.status_code == 429
    assert response.json() == {"detail": "AI budget exceeded"}
    assert providers.calls == []


# --- cooldown ---


def test_cooldown_skips_a_failed_provider_and_then_recovers(client, providers, clock):
    providers.set(PRIMARY, http(503), None)
    client.post("/assess", json=ASSESS)
    client.post("/assess", json=ASSESS)
    assert providers.calls == [PRIMARY, GROQ, GROQ]
    assert client.get("/health").json()["model"] == GROQ
    clock[0] += 61
    assert client.get("/health").json()["model"] == PRIMARY
    client.post("/assess", json=ASSESS)
    assert providers.calls[3:] == [PRIMARY]


def test_every_provider_has_its_own_cooldown(client, providers, clock):
    for name in (PRIMARY, GROQ, LOCAL):
        providers.set(name, http(503), None)
    assert client.post("/assess", json=ASSESS).status_code == 500
    clock[0] += 16  # Gemma's is the shortest
    assert client.post("/assess", json=ASSESS).status_code == 200
    assert providers.calls[3:] == [LOCAL]
    clock[0] += 45
    assert client.post("/assess", json=ASSESS).status_code == 200
    assert providers.calls[4:] == [PRIMARY]


def test_retry_after_is_respected(client, providers, clock):
    providers.set(PRIMARY, http(429, headers={"Retry-After": "300"}), None)
    providers.set(GROQ, http(429, headers={"retry-after": "7"}), None)
    client.post("/assess", json=ASSESS)
    clock[0] += 8
    client.post("/assess", json=ASSESS)
    clock[0] += 291  # 299 s after Gemini's answer
    client.post("/assess", json=ASSESS)
    clock[0] += 2
    client.post("/assess", json=ASSESS)
    assert providers.calls == [PRIMARY, GROQ, LOCAL, GROQ, GROQ, PRIMARY]


def test_no_retry_after_can_block_a_provider_for_good(clock):
    pause = QuotaPause()
    pause.start(10**9)
    clock[0] += 24 * 60 * 60 - 1
    assert pause.active()
    clock[0] += 2
    assert not pause.active()


def test_a_shorter_cooldown_does_not_cut_a_longer_one(clock):
    pause = QuotaPause()
    pause.start(300)
    pause.start(2)
    clock[0] += 299
    assert pause.active()


# --- the daily cap ---


def test_daily_cap_counts_both_clouds_and_leaves_local_gemma(
    client, providers, monkeypatch
):
    monkeypatch.setenv("AI_DAILY_REQUEST_LIMIT", "2")
    providers.set(PRIMARY, http(503))
    client.post("/assess", json=ASSESS)
    assert main.daily_cap._count == 2
    assert client.post("/assess", json=ASSESS).status_code == 200
    assert providers.calls == [PRIMARY, GROQ, LOCAL]
    assert client.get("/health").json()["model"] == LOCAL


def test_daily_cap_without_a_local_model_is_429(client, providers, monkeypatch):
    monkeypatch.setenv("AI_DAILY_REQUEST_LIMIT", "0")
    monkeypatch.setenv("AI_FALLBACK_MODEL", "")
    response = client.post("/assess", json=ASSESS)
    assert response.status_code == 429
    assert response.json() == {"detail": "AI budget exceeded"}
    assert providers.calls == []


# --- one time budget ---

# The backend's read timeouts with AI_LOCAL_INFERENCE=1 (backend/app/ai_client.py)
# and the frontend's wait for a whole round (frontend/api.py).
BACKEND_READ = {"assess": 33, "reply": 48, "feedback": 125}
FRONTEND_ROUND = 105


@ENDPOINTS
def test_slow_providers_share_one_budget(providers, timed, path):
    for name in (PRIMARY, GROQ, LOCAL):
        providers.set(name, 1000)
    [(answer, seconds)] = timed(path)
    assert answer.status_code == 504
    assert answer.detail == "AI model timed out"
    assert providers.tried() == [PRIMARY, GROQ, LOCAL]
    assert seconds == pytest.approx(main.LOCAL_DEADLINES[path], abs=0.6)
    assert seconds < BACKEND_READ[path]


@ENDPOINTS
def test_gemma_still_has_time_after_two_timeouts(providers, timed, path):
    providers.set(PRIMARY, 1000)
    providers.set(GROQ, 1000)
    # Slower than Gemma's measured 4 s, 28 s and 29 s (docs/gemini.md).
    providers.set(LOCAL, {"assess": 10, "reply": 29, "feedback": 60}[path])
    [(answer, _)] = timed(path)
    assert not isinstance(answer, HTTPException), answer.detail
    assert providers.tried() == [PRIMARY, GROQ, LOCAL]


def test_worst_round_fits_the_frontends_wait(providers, timed):
    """/assess then /reply: the second call skips what the first found down."""
    providers.set(PRIMARY, 1000)
    providers.set(GROQ, 1000)
    providers.set(LOCAL, 10)
    (_, assess), (reply, reply_seconds) = timed("assess", "reply")
    assert not isinstance(reply, HTTPException)
    assert providers.calls[:3] == [PRIMARY, GROQ, LOCAL]
    assert set(providers.calls[3:]) == {LOCAL}
    assert assess + reply_seconds < FRONTEND_ROUND
    backstops = sum(
        main.LOCAL_DEADLINES[path] + main.CHAIN_GRACE_SECONDS
        for path in ("assess", "reply")
    )
    assert backstops < FRONTEND_ROUND


def test_one_provider_at_a_time(providers, timed):
    providers.set(PRIMARY, 1000)
    [(_, seconds)] = timed("assess")
    assert seconds == pytest.approx(model_routing.PRIMARY_TIMEOUTS["assess"])
    assert providers.calls == [PRIMARY, GROQ]


def test_configured_timeouts_cannot_starve_the_next_provider(
    providers, timed, monkeypatch
):
    monkeypatch.setenv("AI_PRIMARY_TIMEOUTS", "900,900,900")
    providers.set(PRIMARY, 1000)
    [(answer, seconds)] = timed("assess")
    assert seconds == pytest.approx(10)  # a third of 30
    assert answer.strength == "FAIR"
    monkeypatch.setenv("AI_PRIMARY_TIMEOUTS", "2,3,4")
    main.busy_pause._until = 0
    [(_, seconds)] = timed("assess")
    assert seconds == pytest.approx(2)


@pytest.mark.parametrize("value", ["fast", "1,2", "0,1,2", "nan,1,2"])
def test_invalid_timeouts_keep_the_defaults(monkeypatch, value):
    monkeypatch.setenv("AI_PRIMARY_TIMEOUTS", value)
    budget = model_routing.Budget(30)
    assert budget.stage("assess", None, 1) == model_routing.PRIMARY_TIMEOUTS["assess"]


# --- configuration and logs ---


def test_missing_groq_key_skips_groq(client, providers, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    providers.set(PRIMARY, http(503))
    assert client.post("/assess", json=ASSESS).status_code == 200
    assert providers.calls == [PRIMARY, LOCAL]
    assert any("GROQ_API_KEY" in w for w in model_routing.configuration_warnings())


@pytest.mark.parametrize("name", ["openai:gpt-5", "groq:", "ollama:gemma3:4b"])
def test_only_groq_can_be_the_cloud_backup(monkeypatch, name):
    monkeypatch.setenv("AI_BACKUP_MODEL", name)
    assert model_routing.fallback_models() == [LOCAL]
    assert not model_routing.chain_enabled()
    assert "ignored" in model_routing.configuration_warnings()[0]


def test_cloud_served_gemma_is_not_the_local_backup(client, providers, monkeypatch):
    monkeypatch.setenv("AI_FALLBACK_MODEL", "ollama:gemma3:4b-cloud")
    assert model_routing.fallback_models() == [GROQ]
    monkeypatch.setenv("AI_FALLBACK_MODEL", LOCAL)
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://ollama.example.com/v1")
    providers.set(PRIMARY, http(503))
    providers.set(GROQ, http(503))
    response = client.post("/assess", json=ASSESS)
    assert response.status_code == 500
    assert response.json() == {"detail": "AI model misconfigured"}
    assert LOCAL not in providers.calls


def test_logs_name_the_route_but_never_the_content(client, providers, caplog):
    caplog.set_level(logging.INFO, logger="ai-service")
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, ModelAPIError(GROQ, SECRET))
    assert client.post("/reply", json=REPLY).status_code == 200
    client.post("/reply", json=REPLY)
    text = caplog.text
    assert f"reply provider unavailable: model={PRIMARY} reason=quota" in text
    assert f"reply provider unavailable: model={GROQ} reason=unreachable" in text
    assert f"reply skipping provider: model={GROQ} reason=cooldown" in text
    assert f"route=local-fallback model={LOCAL} elapsed_ms=" in text
    for private in (SECRET, "test-only", REPLY["user_message"], "team lead work"):
        assert private not in text
