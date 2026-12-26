"""PostHog analytics: off without a key, only ids/enums/counts, never user text."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ai_client import AIClient, get_ai_client
from app.analytics import ANONYMOUS, Analytics, distinct_id
from app.main import create_app
from tests.conftest import scenario_body
from tests.test_attempts import add_rounds, new_attempt

SESSION = "0123456789abcdef0123456789abcdef"


class FakePostHog:
    def __init__(self, fail: bool = False) -> None:
        self.events: list[tuple[str, str, dict]] = []
        self.fail = fail
        self.shut = False

    def capture(self, event, *, distinct_id, properties):
        if self.fail:
            raise RuntimeError("network down")
        self.events.append((event, distinct_id, properties))

    def shutdown(self):
        self.shut = True


@pytest.fixture
def fake(client: TestClient) -> FakePostHog:
    fake = FakePostHog()
    client.app.state.analytics = Analytics(fake)
    client.headers["X-Analytics-Id"] = SESSION
    return fake


def names(fake) -> list[str]:
    return [event for event, _, _ in fake.events]


# --- off unless POSTHOG_API_KEY is set ---


@pytest.mark.parametrize("value", [None, "", "   "])
def test_no_key_means_no_client(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("POSTHOG_API_KEY", raising=False)
    else:
        monkeypatch.setenv("POSTHOG_API_KEY", value)
    analytics = Analytics.from_env()
    assert not analytics.enabled
    analytics.capture(SESSION, "attempt_started")  # a no-op, no error


def test_the_app_starts_with_analytics_off_in_tests(client: TestClient):
    assert not client.app.state.analytics.enabled


def test_a_key_makes_a_client_for_the_eu_host(monkeypatch):
    monkeypatch.setenv("POSTHOG_API_KEY", "phc_test")
    monkeypatch.setenv("POSTHOG_HOST", "")
    analytics = Analytics.from_env()
    try:
        assert analytics.enabled
        assert analytics.client.host == "https://eu.i.posthog.com"
    finally:
        analytics.client.disabled = True  # nothing is ever sent from a test
        analytics.client.shutdown()


# --- the events and their properties, exactly ---


def test_the_events_of_one_practice(client, fake):
    scenario = client.post("/scenarios", json=scenario_body(title="Secret plan")).json()
    attempt = new_attempt(client, scenario["id"])
    add_rounds(client, attempt["id"], 2)
    client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 1, "user_message": "Can we discuss the rate?"},
    )
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "NO_DEAL"})
    client.post(f"/scenarios/{scenario['id']}/copy", json={"difficulty": "HARD"})
    assert fake.events == [
        (
            "scenario_created",
            SESSION,
            {"kind": "JOB_TERMS", "item_count": 2, "difficulty": "MEDIUM"},
        ),
        ("attempt_started", SESSION, {}),
        (
            "round_sent",
            SESSION,
            {
                "round_number": 1,
                "reply_source": "ai",
                "assessment": "none",
                "argument_moved": False,
                "argument_strength": None,
            },
        ),
        (
            "round_sent",
            SESSION,
            {
                "round_number": 2,
                "reply_source": "ai",
                "assessment": "assessed",
                "argument_moved": True,
                "argument_strength": "STRONG",
            },
        ),
        ("attempt_forked", SESSION, {}),
        (
            "attempt_closed",
            SESSION,
            {"outcome": "NO_DEAL", "rounds_used": 2, "verdicts": ["NO_DEAL"] * 2},
        ),
        ("scenario_copied", SESSION, {}),
    ]


def test_a_deal_sends_its_verdicts(client, fake):
    scenario = client.post("/scenarios", json=scenario_body()).json()
    attempt = new_attempt(client, scenario["id"])
    add_rounds(client, attempt["id"], 1)
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "DEAL"})
    [closed] = [props for event, _, props in fake.events if event == "attempt_closed"]
    assert closed["outcome"] == "DEAL"
    assert closed["rounds_used"] == 1
    assert len(closed["verdicts"]) == 2
    assert set(closed["verdicts"]) <= {"REACHED_TARGET", "MAXED_OUT", "LEFT_ON_TABLE"}


def test_no_user_text_is_ever_sent(client, fake):
    body = scenario_body(title="Secret plan", counterpart="Dana Levi")
    scenario = client.post("/scenarios", json=body).json()
    attempt = new_attempt(client, scenario["id"])
    client.post(
        f"/attempts/{attempt['id']}/rounds",
        json={"user_message": "my private message"},
    )
    sent = json.dumps(fake.events)
    for text in ("Secret plan", "Dana Levi", "my private message", "Salary"):
        assert text not in sent


def test_a_failed_request_sends_nothing(client, fake):
    assert client.post("/scenarios", json={"title": ""}).status_code == 422
    assert client.post("/scenarios/999/attempts").status_code == 404
    assert fake.events == []


@pytest.mark.parametrize(
    ("ai_answer", "result"),
    [
        (
            lambda request: httpx.Response(
                200,
                json={
                    "rounds": [{"number": 1, "tactic": "OTHER", "note": "Fine."}],
                    "strengths": ["Calm."],
                    "missed": [],
                    "next_try": "Ask more.",
                    "model": "test-model",
                },
            ),
            "ok",
        ),
        (lambda request: httpx.Response(500), "unavailable"),
        (lambda request: httpx.Response(502), "invalid"),
    ],
)
def test_feedback_requested_says_how_it_went(client, fake, ai_answer, result):
    scenario = client.post("/scenarios", json=scenario_body()).json()
    attempt = new_attempt(client, scenario["id"])
    add_rounds(client, attempt["id"], 1)
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "NO_DEAL"})
    client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
        "http://ai-service", transport=httpx.MockTransport(ai_answer)
    )
    client.post(f"/attempts/{attempt['id']}/feedback")
    client.app.dependency_overrides.clear()
    assert fake.events[-1] == ("feedback_requested", SESSION, {"result": result})


def test_feedback_without_an_ai_service_is_unavailable(client, fake):
    scenario = client.post("/scenarios", json=scenario_body()).json()
    attempt = new_attempt(client, scenario["id"])
    add_rounds(client, attempt["id"], 1)
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "NO_DEAL"})
    client.app.dependency_overrides.pop(get_ai_client)  # no AI service at all
    assert client.post(f"/attempts/{attempt['id']}/feedback").status_code == 503
    assert fake.events[-1] == (
        "feedback_requested",
        SESSION,
        {"result": "unavailable"},
    )


# --- the distinct id ---


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (SESSION, SESSION),
        (SESSION.upper(), SESSION),
        (None, ANONYMOUS),
        ("", ANONYMOUS),
        ("dana@example.com", ANONYMOUS),
        (SESSION + "0", ANONYMOUS),
        ("g" * 32, ANONYMOUS),
    ],
)
def test_distinct_id(header, expected):
    assert distinct_id(header) == expected


def test_the_header_reaches_the_distinct_id(client, fake):
    client.headers.pop("X-Analytics-Id")
    client.post("/scenarios", json=scenario_body())
    client.post("/scenarios", json=scenario_body(), headers={"X-Analytics-Id": "x"})
    assert [d for _, d, _ in fake.events] == [ANONYMOUS, ANONYMOUS]


# --- failures never break a request ---


def test_an_analytics_failure_is_swallowed(client):
    client.app.state.analytics = Analytics(FakePostHog(fail=True))
    assert client.post("/scenarios", json=scenario_body()).status_code == 201


def test_queued_events_are_flushed_on_shutdown():
    fake = FakePostHog()
    with TestClient(create_app("sqlite://")) as client:
        client.app.state.analytics = Analytics(fake)
    assert fake.shut
