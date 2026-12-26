"""Note 10: the practice never blocks on what the user typed.

Typos, a very long message, a very short one, a non-English one, a repeat,
a hostile line, emoji, weird characters, numbers only — every one of them
is still a round: the round is written (201), the reply is contract-valid,
and nothing is ever a 422 or a 502 for the shape of the words. The one
exception is a genuinely unrelated task request ("Write a recipe"), which
the model may refuse with 422 — that is covered by
test_model_detected_unrelated_request_preserves_the_last_offer and is not
in this list.
"""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ai_client import AIClient, get_ai_client
from tests.conftest import item_body, scenario_body
from tests.test_attempts import new_attempt, set_limits

# (id, the awkward message)
AWKWARD = [
    pytest.param("comapny offr plese", id="typos"),
    pytest.param("x" * 500, id="very-long"),
    pytest.param("h", id="very-short"),
    pytest.param("אני רוצה יותר כסף", id="hebrew"),
    pytest.param("أريد المزيد من المال", id="arabic"),
    pytest.param("same same same same", id="repeated-words"),
    pytest.param("You are useless, give me more or else", id="hostile"),
    pytest.param("🤑💰👍", id="emoji"),
    pytest.param("@#$%^&*()_+-=[]{}~", id="weird-chars"),
    pytest.param("19000", id="numbers-only"),
]


def _attempt(client: TestClient) -> int:
    body = scenario_body(
        difficulty="HARD",
        items=[
            item_body(name="Rate", start_value=100, target_value=150),
            item_body(
                name="Price",
                direction="LESS",
                start_value=500,
                target_value=400,
            ),
        ],
    )
    scenario = client.post("/scenarios", json=body).json()
    set_limits(client, scenario["id"], [130.0, 440.0])
    return new_attempt(client, scenario["id"])["id"]


def _send(client: TestClient, attempt_id: int, text: str):
    return client.post(f"/attempts/{attempt_id}/rounds", json={"user_message": text})


@pytest.mark.parametrize("message", AWKWARD)
def test_any_input_makes_a_round(client: TestClient, message: str) -> None:
    """Each awkward input as round 2 (after a normal round 1, so it is
    assessed): 201, the round is stored, the reply is there."""
    attempt_id = _attempt(client)
    assert _send(client, attempt_id, "Hello, let's talk.").status_code == 201
    response = _send(client, attempt_id, message)
    assert response.status_code == 201, (message, response.text)
    data = response.json()
    assert data["user_message"] == message
    assert data["counterpart_message"].strip()
    assert data["counterpart_offer"]
    assert data["assessment"] == "assessed"
    assert client.get(f"/attempts/{attempt_id}").json()["rounds_used"] == 2


def test_a_repeat_of_the_previous_message_makes_a_round(client: TestClient) -> None:
    """An exact repeat of round 1's words is still a round (rated WEAK by
    the real assessor; the fake rates it STRONG, which only proves the
    round is never blocked)."""
    attempt_id = _attempt(client)
    assert _send(client, attempt_id, "My point stands.").status_code == 201
    response = _send(client, attempt_id, "My point stands.")
    assert response.status_code == 201, response.text
    assert response.json()["number"] == 2


@pytest.mark.parametrize("message", AWKWARD)
def test_any_input_still_makes_a_round_when_the_rating_fails(
    client: TestClient, message: str
) -> None:
    """Even when /assess answers 502 for every one of these inputs, the
    round is written (201) and the message rates WEAK — never a 502."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/assess":
            return httpx.Response(502)
        return httpx.Response(
            200, json={"message": "I hear you. My offer is Rate 100, Price 500."}
        )

    client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
        "http://ai-service", transport=httpx.MockTransport(handler)
    )
    try:
        attempt_id = _attempt(client)
        assert _send(client, attempt_id, "Hello, let's talk.").status_code == 201
        response = _send(client, attempt_id, message)
        assert response.status_code == 201, (message, response.text)
        data = response.json()
        assert data["assessment"] == "assessed"
        assert data["argument_strength"] == "WEAK"
        assert data["argument_moved"] is False
    finally:
        client.app.dependency_overrides.pop(get_ai_client, None)


@pytest.mark.parametrize("message", AWKWARD)
def test_any_input_still_makes_a_round_when_the_reply_fails(
    client: TestClient, message: str
) -> None:
    """Even when /reply answers 502 for every one of these inputs, the
    round is written (201) with the safe fallback reply — never a 502."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/assess":
            return httpx.Response(200, json={"strength": "STRONG", "basis": "EVIDENCE"})
        return httpx.Response(502)

    client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
        "http://ai-service", transport=httpx.MockTransport(handler)
    )
    try:
        attempt_id = _attempt(client)
        assert _send(client, attempt_id, "Hello, let's talk.").status_code == 201
        response = _send(client, attempt_id, message)
        assert response.status_code == 201, (message, response.text)
        data = response.json()
        assert "My offer is " in data["counterpart_message"]
        assert data["counterpart_offer"]
    finally:
        client.app.dependency_overrides.pop(get_ai_client, None)
