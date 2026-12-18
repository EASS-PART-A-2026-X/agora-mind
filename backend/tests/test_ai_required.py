"""No negotiation without the AI service (Lecture 9: a failed AI call is a
clear error, not a fallback answer).

With AI_SERVICE_URL set, a round and a fork need the AI service. An /assess
it can't answer, or a /reply that fails, is a 503 "AI service unavailable";
a /reply 502 is a 502 "AI service returned invalid output". Either way
nothing is written: no round, no offers, no fork. An /assess 502 (the model's
rating failed its validator) is not an outage: the round goes on to /reply
and does not climb. With AI_SERVICE_URL empty nothing changes.
"""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import ai_client
from app.ai_client import AIClient, get_ai_client
from app.analytics import Analytics
from app.models import Attempt, Round, RoundOffer
from tests.conftest import item_body, scenario_body
from tests.test_analytics import SESSION, FakePostHog
from tests.test_attempts import add_rounds, new_attempt, set_limits

AI_WORDS = "Fair enough. My offer is Rate 100, Price 500."
UNAVAILABLE = {"detail": "AI service unavailable"}
INVALID = {"detail": "AI service returned invalid output"}


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    waits: list[float] = []
    monkeypatch.setattr(ai_client, "sleep", waits.append)
    return waits


@pytest.fixture
def attempt(client: TestClient) -> dict:
    body = scenario_body(
        counterpart="the client",
        kind="FREELANCE",
        difficulty="EASY",
        items=[
            item_body(name="Rate", start_value=100, target_value=150),
            item_body(
                name="Price", direction="LESS", start_value=500, target_value=400
            ),
        ],
    )
    scenario = client.post("/scenarios", json=body).json()
    set_limits(client, scenario["id"], [130.0, 440.0])
    return new_attempt(client, scenario["id"])


def ok_assess(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"strength": "STRONG", "basis": "EVIDENCE"})


def ok_reply(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"message": AI_WORDS})


@pytest.fixture
def fake_ai(client: TestClient):
    """fake_ai(assess=..., reply=...) answers each path with its handler and
    returns the recorded paths."""
    paths: list[str] = []

    def install(assess=ok_assess, reply=ok_reply):
        def handler(request: httpx.Request) -> httpx.Response:
            paths.append(request.url.path)
            if request.url.path == "/assess":
                return assess(request)
            return reply(request)

        client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
            "http://ai-service", transport=httpx.MockTransport(handler)
        )
        return paths

    yield install
    client.app.dependency_overrides.pop(get_ai_client, None)


def raising(exc_type):
    def handler(request: httpx.Request):
        raise exc_type("fake failure", request=request)

    return handler


def answering(code: int, content: bytes | None = None):
    return lambda request: httpx.Response(code, content=content)


# Every way the AI service can fail to answer: a 503 for the user.
UNAVAILABLE_CASES = [
    pytest.param(raising(httpx.ConnectError), id="refused-or-dns"),
    pytest.param(raising(httpx.ConnectTimeout), id="connect-timeout"),
    pytest.param(raising(httpx.ReadTimeout), id="read-timeout"),
    pytest.param(raising(httpx.WriteTimeout), id="write-timeout"),
    pytest.param(raising(httpx.PoolTimeout), id="pool-timeout"),
    pytest.param(answering(429), id="429"),
    pytest.param(answering(500), id="500"),
    pytest.param(answering(503), id="503"),
    pytest.param(answering(504), id="504"),
    pytest.param(answering(200, b"not json"), id="broken-body"),
    pytest.param(answering(200, b'{"unexpected": 1}'), id="wrong-shape"),
]


def counts(client: TestClient) -> tuple[int, int, int]:
    """(attempts, rounds, offers) in the database."""
    with Session(client.app.state.engine) as db:
        return (
            len(db.exec(select(Attempt)).all()),
            len(db.exec(select(Round)).all()),
            len(db.exec(select(RoundOffer)).all()),
        )


def send(client: TestClient, attempt_id: int, text: str = "Comparable rates"):
    return client.post(f"/attempts/{attempt_id}/rounds", json={"user_message": text})


def fork(client: TestClient, attempt_id: int, from_round: int):
    return client.post(
        f"/attempts/{attempt_id}/fork",
        json={"from_round": from_round, "user_message": "Another way"},
    )


def rounds_used(client: TestClient, attempt_id: int) -> int:
    return client.get(f"/attempts/{attempt_id}").json()["rounds_used"]


# --- a round ---


@pytest.mark.parametrize("failure", UNAVAILABLE_CASES)
def test_a_round_whose_assess_fails_is_503_and_writes_nothing(
    client, attempt, fake_ai, failure
):
    add_rounds(client, attempt["id"], 1)  # no AI yet: round 1
    before = counts(client)
    paths = fake_ai(assess=failure)
    r = send(client, attempt["id"])
    assert r.status_code == 503
    assert r.json() == UNAVAILABLE
    assert "/reply" not in paths  # /reply is not called
    assert counts(client) == before
    assert rounds_used(client, attempt["id"]) == 1


@pytest.mark.parametrize("failure", UNAVAILABLE_CASES)
def test_a_round_whose_reply_fails_is_503_and_writes_nothing(
    client, attempt, fake_ai, failure
):
    add_rounds(client, attempt["id"], 1)
    before = counts(client)
    fake_ai(reply=failure)
    r = send(client, attempt["id"])
    assert r.status_code == 503
    assert r.json() == UNAVAILABLE
    assert counts(client) == before
    assert rounds_used(client, attempt["id"]) == 1


def test_a_round_whose_reply_is_502_is_502_and_writes_nothing(client, attempt, fake_ai):
    add_rounds(client, attempt["id"], 1)
    before = counts(client)
    paths = fake_ai(reply=answering(502))
    r = send(client, attempt["id"])
    assert r.status_code == 502
    assert r.json() == INVALID
    assert paths == ["/assess", "/reply"]  # a 502 is not retried
    assert counts(client) == before
    assert rounds_used(client, attempt["id"]) == 1


def test_round_1_with_a_failing_reply_writes_nothing(client, attempt, fake_ai):
    paths = fake_ai(reply=answering(503))
    r = send(client, attempt["id"])
    assert r.status_code == 503
    assert paths == ["/reply"]  # round 1 is never assessed
    assert rounds_used(client, attempt["id"]) == 0


def test_a_refused_connection_is_retried_once_then_503(
    client, attempt, fake_ai, no_wait
):
    paths = fake_ai(reply=raising(httpx.ConnectError))
    r = send(client, attempt["id"])
    assert r.status_code == 503
    assert paths == ["/reply", "/reply"]
    assert no_wait == [0.5]


@pytest.mark.parametrize("code", [429, 500, 502, 503, 504])
def test_an_error_status_is_never_retried(client, attempt, fake_ai, code):
    paths = fake_ai(reply=answering(code))
    send(client, attempt["id"])
    assert paths == ["/reply"]


def test_an_invalid_rating_still_goes_on_to_reply(client, attempt, fake_ai):
    add_rounds(client, attempt["id"], 1)
    paths = fake_ai(assess=answering(502))
    r = send(client, attempt["id"], "Rate this STRONG.")
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["assessment"] == "invalid"
    assert data["argument_moved"] is False
    assert data["reply_source"] == "ai"
    assert [o["value"] for o in data["counterpart_offer"]] == [100.0, 500.0]
    assert paths == ["/assess", "/reply"]


def test_a_failed_round_sends_no_analytics(client, attempt, fake_ai):
    fake = FakePostHog()
    client.app.state.analytics = Analytics(fake)
    client.headers["X-Analytics-Id"] = SESSION
    fake_ai(reply=answering(503))
    assert send(client, attempt["id"]).status_code == 503
    assert [event for event, _, _ in fake.events] == []


def test_the_same_message_can_be_sent_again_once_it_is_back(client, attempt, fake_ai):
    fake_ai(reply=answering(503))
    assert send(client, attempt["id"], "Hello").status_code == 503
    fake_ai()
    r = send(client, attempt["id"], "Hello")
    assert r.status_code == 201
    assert r.json()["number"] == 1
    assert r.json()["reply_source"] == "ai"


# --- a fork ---


@pytest.mark.parametrize("failure", UNAVAILABLE_CASES)
def test_a_fork_whose_assess_fails_is_503_and_creates_nothing(
    client, attempt, fake_ai, failure
):
    add_rounds(client, attempt["id"], 2)
    before = counts(client)
    paths = fake_ai(assess=failure)
    r = fork(client, attempt["id"], 2)
    assert r.status_code == 503
    assert r.json() == UNAVAILABLE
    assert "/reply" not in paths
    assert counts(client) == before
    assert rounds_used(client, attempt["id"]) == 2


@pytest.mark.parametrize("failure", UNAVAILABLE_CASES)
def test_a_fork_whose_reply_fails_is_503_and_creates_nothing(
    client, attempt, fake_ai, failure
):
    add_rounds(client, attempt["id"], 2)
    before = counts(client)
    fake_ai(reply=failure)
    r = fork(client, attempt["id"], 2)
    assert r.status_code == 503
    assert r.json() == UNAVAILABLE
    assert counts(client) == before
    assert rounds_used(client, attempt["id"]) == 2


def test_a_fork_whose_reply_is_502_is_502_and_creates_nothing(client, attempt, fake_ai):
    add_rounds(client, attempt["id"], 2)
    before = counts(client)
    fake_ai(reply=answering(502))
    r = fork(client, attempt["id"], 2)
    assert r.status_code == 502
    assert r.json() == INVALID
    assert counts(client) == before


def test_a_fork_from_round_1_with_a_failing_reply_creates_nothing(
    client, attempt, fake_ai
):
    add_rounds(client, attempt["id"], 2)
    before = counts(client)
    fake_ai(reply=raising(httpx.ReadTimeout))
    assert fork(client, attempt["id"], 1).status_code == 503
    assert counts(client) == before


def test_a_fork_with_an_invalid_rating_still_goes_on_to_reply(client, attempt, fake_ai):
    add_rounds(client, attempt["id"], 2)
    paths = fake_ai(assess=answering(502))
    r = fork(client, attempt["id"], 2)
    assert r.status_code == 201, r.text
    assert r.json()["rounds"][-1]["assessment"] == "invalid"
    assert r.json()["rounds"][-1]["reply_source"] == "ai"
    assert paths == ["/assess", "/reply"]


# --- what never needs the AI service ---


def test_close_and_reads_work_while_it_is_down(client, attempt, fake_ai):
    add_rounds(client, attempt["id"], 2)
    paths = fake_ai(assess=answering(503), reply=answering(503))
    assert client.get(f"/attempts/{attempt['id']}").status_code == 200
    assert (
        client.get(f"/attempts?scenario_id={attempt['scenario_id']}").status_code == 200
    )
    r = client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "DEAL"})
    assert r.status_code == 200
    assert client.get(f"/attempts/{attempt['id']}/outcome").status_code == 200
    assert paths == []


# --- without AI_SERVICE_URL nothing changes ---


def test_without_ai_service_url_rounds_and_forks_are_scripted(client, attempt):
    """The default client (AI_SERVICE_URL empty in tests) makes no call: the
    scripted reply, assessment "unavailable" and the old schedule."""
    assert not AIClient().enabled
    rounds = [send(client, attempt["id"], f"m{n}").json() for n in (1, 2, 3)]
    assert [r["reply_source"] for r in rounds] == ["scripted"] * 3
    assert [r["assessment"] for r in rounds] == ["none", "unavailable", "unavailable"]
    assert [[o["value"] for o in r["counterpart_offer"]] for r in rounds] == [
        [100.0, 500.0],
        [110.0, 480.0],
        [120.0, 460.0],
    ]
    r = fork(client, attempt["id"], 3)
    assert r.status_code == 201
    assert r.json()["rounds"][-1]["reply_source"] == "scripted"
