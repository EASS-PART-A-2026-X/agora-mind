"""Rounds and forks with the AI service faked by httpx.MockTransport.

The AI service writes only the words. The offers stay scripted and the hidden
limit never leaves the backend. With AI_SERVICE_URL set, any AI problem is a
503 and writes nothing — except a 502, which never fails the round (note 10):
a 502 from /reply falls back to the safe reply, a 502 from /assess rates the
message WEAK.
"""

import json
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import ai_client
from app.ai_client import REPLY_TIMEOUT, AIClient, get_ai_client
from app.db import make_engine
from app.main import create_app
from app.models import Attempt, AttemptStatus, Round, RoundOffer
from app.routers import attempts
from tests.conftest import install_fake_ai, item_body, scenario_body
from tests.test_attempts import add_rounds, new_attempt, set_limits

AI_WORDS = "Fair enough. My offer is Rate 100, Price 500."
LIMITS = [130.0, 440.0]


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    """The connect retry waits 0.5 s; record it instead of sleeping."""
    waits: list[float] = []
    monkeypatch.setattr(ai_client, "sleep", waits.append)
    return waits


@pytest.fixture
def scen(client: TestClient) -> dict:
    body = scenario_body(
        counterpart="the client",
        counterpart_role="Procurement lead",
        counterpart_traits=["careful", "polite"],
        kind="FREELANCE",
        difficulty="MEDIUM",
        items=[
            item_body(name="Rate", start_value=100, target_value=150),
            item_body(
                name="Price", direction="LESS", start_value=500, target_value=400
            ),
        ],
    )
    response = client.post("/scenarios", json=body)
    assert response.status_code == 201
    data = response.json()
    set_limits(client, data["id"], LIMITS)
    return data


@pytest.fixture
def attempt(client: TestClient, scen: dict) -> dict:
    return new_attempt(client, scen["id"])


@pytest.fixture
def fake_ai(client: TestClient):
    """fake_ai(handler) routes the backend's ai-service calls to handler(request)."""
    calls: list[httpx.Request] = []

    def install(handler):
        def recording(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return handler(request)

        def make() -> AIClient:
            return AIClient(
                "http://ai-service", transport=httpx.MockTransport(recording)
            )

        client.app.dependency_overrides[get_ai_client] = make
        return calls

    yield install
    client.app.dependency_overrides.pop(get_ai_client, None)


def answer(message: str = AI_WORDS):
    """/reply answers `message`; /assess (from round 2) rates STRONG."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/assess":
            return httpx.Response(200, json={"strength": "STRONG", "basis": "EVIDENCE"})
        return httpx.Response(200, json={"message": message})

    return handler


def send(client: TestClient, attempt_id: int, text: str = "Hello there"):
    return client.post(f"/attempts/{attempt_id}/rounds", json={"user_message": text})


def raise_(exc_type):
    def handler(request: httpx.Request):
        raise exc_type("fake failure", request=request)

    return handler


# --- the AI reply is used ---


def test_the_ai_reply_is_used(client, attempt, fake_ai):
    calls = fake_ai(answer())
    r = send(client, attempt["id"])
    assert r.status_code == 201
    data = r.json()
    assert data["counterpart_message"] == AI_WORDS
    assert data["reply_source"] == "ai"
    # The offers are still the scripted ones: round 1 offers the start values.
    assert [o["value"] for o in data["counterpart_offer"]] == [100.0, 500.0]
    [sent] = calls
    assert (sent.method, sent.url.path) == ("POST", "/reply")
    assert json.loads(sent.content) == {
        "counterpart": "the client",
        "counterpart_role": "Procurement lead",
        "counterpart_traits": ["careful", "polite"],
        "kind_label": "Freelance",
        "difficulty": "MEDIUM",
        "round_number": 1,
        "final": False,
        "user_message": "Hello there",
        "history": [],
        "offers_text": "Rate 100, Price 500",
    }
    # It is stored, not just returned.
    stored = client.get(f"/attempts/{attempt['id']}").json()["rounds"][0]
    assert stored["counterpart_message"] == AI_WORDS
    assert stored["reply_source"] == "ai"


def test_history_holds_the_last_nine_turns(client, fake_ai):
    # Ten rounds need a HARD scenario (MEDIUM stops at 5, EASY at 3).
    body = scenario_body(
        counterpart="the client",
        kind="FREELANCE",
        difficulty="HARD",
        items=[
            item_body(name="Rate", start_value=100, target_value=150),
            item_body(
                name="Price", direction="LESS", start_value=500, target_value=400
            ),
        ],
    )
    scenario = client.post("/scenarios", json=body).json()
    set_limits(client, scenario["id"], LIMITS)
    attempt = new_attempt(client, scenario["id"])
    calls = fake_ai(answer())
    for i in range(10):
        assert send(client, attempt["id"], f"message {i + 1}").status_code == 201
    replies = [json.loads(c.content) for c in calls if c.url.path == "/reply"]
    assert replies[5]["round_number"] == 6
    assert [turn["user"] for turn in replies[5]["history"]] == [
        "message 1",
        "message 2",
        "message 3",
        "message 4",
        "message 5",
    ]
    last = replies[-1]
    assert last["round_number"] == 10
    assert [turn["user"] for turn in last["history"]] == [
        f"message {i}" for i in range(1, 10)
    ]
    assert all(turn["counterpart"] == AI_WORDS for turn in last["history"])


def test_other_kind_sends_its_own_label(client, fake_ai):
    body = scenario_body(kind="OTHER", kind_label="Rent talk")
    scenario = client.post("/scenarios", json=body).json()
    calls = fake_ai(answer("Fine. Salary 20,000, Price 500."))
    send(client, new_attempt(client, scenario["id"])["id"])
    assert json.loads(calls[0].content)["kind_label"] == "Rent talk"


def test_final_is_true_once_every_offer_is_at_its_last_value(
    client, fake_ai, monkeypatch
):
    # A roll of 0.0: every STRONG rating moves them, so each round climbs.
    # HARD reaches the limit after 4 STRONG rounds (round 5): each earns
    # two of the 7 ladder steps. MEDIUM would stop at 5 rounds before the
    # limit is reached.
    body = scenario_body(
        counterpart="the client",
        kind="FREELANCE",
        difficulty="HARD",
        items=[
            item_body(name="Rate", start_value=100, target_value=150),
            item_body(
                name="Price", direction="LESS", start_value=500, target_value=400
            ),
        ],
    )
    scenario = client.post("/scenarios", json=body).json()
    set_limits(client, scenario["id"], LIMITS)
    attempt = new_attempt(client, scenario["id"])
    monkeypatch.setattr(attempts, "move_roll", lambda *args: 0.0)
    calls = fake_ai(answer())
    for _ in range(8):  # Four strong arguments reach the seven-step limit.
        send(client, attempt["id"])
    finals = [json.loads(c.content)["final"] for c in calls if c.url.path == "/reply"]
    assert finals == [False] * 4 + [True] * 4


def test_the_request_never_holds_a_hidden_limit_or_the_users_numbers(
    client, attempt, fake_ai
):
    calls = fake_ai(answer())
    for _ in range(3):  # not at the limit yet (MEDIUM: round 6)
        send(client, attempt["id"])
    for call in calls:
        body = json.loads(call.content)
        text = json.dumps(body)
        for key in ("hidden_limit", "walk_away_value", "target_value", "start_value"):
            assert key not in text
        assert "130" not in text and "440" not in text  # the hidden limits


# --- any AI problem is a 503 and nothing is written; a 502 never fails
# the round (note 10): /reply falls back to the safe reply, /assess rates
# the message WEAK. ---

UNAVAILABLE = {"detail": "AI service unavailable"}
INVALID = {"detail": "AI service returned invalid output"}


def assert_refused(client, response, attempt_id, code=503):
    assert response.status_code == code, response.text
    assert response.json() == (INVALID if code == 502 else UNAVAILABLE)
    assert client.get(f"/attempts/{attempt_id}").json()["rounds"] == []


def test_refused_connection_retries_once_then_503(client, attempt, fake_ai, no_wait):
    calls = fake_ai(raise_(httpx.ConnectError))
    assert_refused(client, send(client, attempt["id"]), attempt["id"])
    assert len(calls) == 2
    assert no_wait == [0.5]


def test_connect_timeout_retries_once_then_503(client, attempt, fake_ai):
    calls = fake_ai(raise_(httpx.ConnectTimeout))
    assert_refused(client, send(client, attempt["id"]), attempt["id"])
    assert len(calls) == 2


def test_refused_then_answering_uses_the_ai(client, attempt, fake_ai):
    def flaky(request):
        if len(calls) == 1:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json={"message": AI_WORDS})

    calls = fake_ai(flaky)
    r = send(client, attempt["id"])
    assert r.json()["reply_source"] == "ai"
    assert len(calls) == 2


def test_read_timeout_is_not_retried(client, attempt, fake_ai, no_wait):
    calls = fake_ai(raise_(httpx.ReadTimeout))
    assert_refused(client, send(client, attempt["id"]), attempt["id"])
    assert len(calls) == 1
    assert no_wait == []


@pytest.mark.parametrize(
    ("ai_status", "code"),
    [(500, 503), (503, 503), (504, 503), (429, 503), (422, 503)],
)
def test_an_error_status_is_not_retried(client, attempt, fake_ai, ai_status, code):
    calls = fake_ai(lambda request: httpx.Response(ai_status))
    assert_refused(client, send(client, attempt["id"]), attempt["id"], code)
    assert len(calls) == 1


def test_a_502_reply_gets_the_safe_reply_and_writes_the_round(client, attempt, fake_ai):
    """Note 10: a 502 from /reply is never a 502 to the user. Round 1's safe
    reply never states the terms — they are already on the table — so it
    answers the user's opening point instead."""
    calls = fake_ai(lambda request: httpx.Response(502))
    response = send(client, attempt["id"])
    assert response.status_code == 201
    data = response.json()
    assert data["counterpart_message"] == (
        "I hear your point. What change are you proposing?"
    )
    assert [o["value"] for o in data["counterpart_offer"]] == [100.0, 500.0]
    assert len(calls) == 1
    assert client.get(f"/attempts/{attempt['id']}").json()["rounds_used"] == 1


def test_a_502_reply_in_round_2_states_the_computed_offer(client, attempt, fake_ai):
    """From round 2 the safe reply states exactly the offer the backend
    computed, so it can never invent a number. (A 502 from /assess rates
    the message WEAK; the round still goes on to /reply.)"""
    fake_ai(answer())
    add_rounds(client, attempt["id"], 1)
    calls = fake_ai(lambda request: httpx.Response(502))
    response = send(client, attempt["id"])
    assert response.status_code == 201
    data = response.json()
    assert data["counterpart_message"] == (
        "I hear you, but my offer stays as it is. My offer is Rate 100, Price 500."
    )
    assert [o["value"] for o in data["counterpart_offer"]] == [100.0, 500.0]
    assert len(calls) == 3  # round 1's /reply, then /assess and /reply
    assert [request.url.path for request in calls[-2:]] == ["/assess", "/reply"]
    assert client.get(f"/attempts/{attempt['id']}").json()["rounds_used"] == 2


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b"not json", id="not-json"),
        pytest.param(b'{"msg": "hi"}', id="wrong-field"),
        pytest.param(b'{"message": ""}', id="empty-message"),
        pytest.param(json.dumps({"message": "x" * 401}).encode(), id="too-long"),
    ],
)
def test_a_broken_body_is_503(client, attempt, fake_ai, body):
    fake_ai(lambda request: httpx.Response(200, content=body))
    assert_refused(client, send(client, attempt["id"]), attempt["id"])


def test_without_ai_service_url_reply_raises_503(monkeypatch):
    monkeypatch.delenv("AI_SERVICE_URL", raising=False)
    ai = AIClient()
    assert not ai.enabled
    with pytest.raises(HTTPException) as exc:
        ai.reply({"anything": 1})
    assert exc.value.status_code == 503
    assert exc.value.detail == "AI service unavailable"
    monkeypatch.setenv("AI_SERVICE_URL", "  ")
    assert not AIClient().enabled


def test_reply_timeouts_are_explicit():
    phases = (
        REPLY_TIMEOUT.connect,
        REPLY_TIMEOUT.read,
        REPLY_TIMEOUT.write,
        REPLY_TIMEOUT.pool,
    )
    assert phases == (2.0, 10.0, 5.0, 2.0)
    ai = AIClient("http://ai-service")
    assert ai._http.timeout == REPLY_TIMEOUT
    ai.close()


# --- the attempt changes while the AI service answers ---


def change_during_call(client, change):
    """A handler that changes the database, then answers."""

    def handler(request):
        with Session(client.app.state.engine) as db:
            change(db)
            db.commit()
        return httpx.Response(200, json={"message": AI_WORDS})

    return handler


def round_count(client, attempt_id: int) -> int:
    with Session(client.app.state.engine) as db:
        return len(db.exec(select(Round).where(Round.attempt_id == attempt_id)).all())


def test_closed_during_the_call_is_409_and_writes_nothing(client, attempt, fake_ai):
    def close_it(db):
        row = db.get(Attempt, attempt["id"])
        row.status = AttemptStatus.NO_DEAL
        db.add(row)

    fake_ai(change_during_call(client, close_it))
    r = send(client, attempt["id"])
    assert r.status_code == 409
    assert r.json() == {
        "detail": f"Attempt {attempt['id']} is NO_DEAL and takes no more rounds"
    }
    assert round_count(client, attempt["id"]) == 0


def test_deleted_during_the_call_is_404_and_writes_nothing(client, attempt, fake_ai):
    fake_ai(
        change_during_call(client, lambda db: db.delete(db.get(Attempt, attempt["id"])))
    )
    r = send(client, attempt["id"])
    assert r.status_code == 404
    assert r.json() == {"detail": f"Attempt {attempt['id']} not found"}
    assert round_count(client, attempt["id"]) == 0


def test_another_round_during_the_call_is_409(client, attempt, fake_ai):
    def add_one(db):
        db.add(Round(attempt_id=attempt["id"], number=1, user_message="other tab"))

    fake_ai(change_during_call(client, add_one))
    r = send(client, attempt["id"])
    assert r.status_code == 409
    assert r.json() == {
        "detail": f"Attempt {attempt['id']} changed while you were waiting. "
        "Reload the page."
    }
    assert round_count(client, attempt["id"]) == 1  # only the other tab's round


# --- forks ---


def test_fork_uses_the_ai_and_copies_reply_sources(client, attempt, fake_ai):
    add_rounds(client, attempt["id"], 3)  # with the default fake AI: all "ai"
    calls = fake_ai(answer())
    r = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 3, "user_message": "A different answer"},
    )
    assert r.status_code == 201
    rounds = r.json()["rounds"]
    assert [x["reply_source"] for x in rounds] == ["ai", "ai", "ai"]
    assert rounds[2]["counterpart_message"] == AI_WORDS
    [_assess, sent] = calls
    body = json.loads(sent.content)
    assert body["round_number"] == 3
    assert body["user_message"] == "A different answer"
    assert [turn["user"] for turn in body["history"]] == ["msg 1", "msg 2"]
    # A fork of the fork, made while the AI service is down: a 503, and no
    # new try.
    child = r.json()["id"]
    assert send(client, child, "round 4").json()["reply_source"] == "ai"
    before = len(client.get("/attempts").json())
    fake_ai(raise_(httpx.ConnectError))
    r2 = client.post(
        f"/attempts/{child}/fork", json={"from_round": 4, "user_message": "Again"}
    )
    assert r2.status_code == 503
    assert r2.json() == UNAVAILABLE
    assert len(client.get("/attempts").json()) == before


def test_a_failing_fork_creates_nothing(client, attempt, fake_ai):
    add_rounds(client, attempt["id"], 2)
    fake_ai(lambda request: httpx.Response(503))
    r = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 2, "user_message": "Another way"},
    )
    assert r.status_code == 503
    assert r.json() == UNAVAILABLE
    assert [a["id"] for a in client.get("/attempts").json()] == [attempt["id"]]


def test_parent_deleted_during_fork_call_is_404(client, attempt, fake_ai):
    add_rounds(client, attempt["id"], 1)

    def delete_parent(db):
        rounds = db.exec(select(Round).where(Round.attempt_id == attempt["id"])).all()
        for row in rounds:
            offers = db.exec(select(RoundOffer).where(RoundOffer.round_id == row.id))
            for offer in offers:
                db.delete(offer)
        db.flush()
        for row in rounds:
            db.delete(row)
        db.flush()
        db.delete(db.get(Attempt, attempt["id"]))

    fake_ai(change_during_call(client, delete_parent))
    r = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 1, "user_message": "Another way"},
    )
    assert r.status_code == 404


# --- older databases ---


def test_older_rounds_get_reply_source_scripted(tmp_path: Path) -> None:
    from app.db import upgrade_schema

    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)) as client:
        install_fake_ai(client.app)
        scenario = client.post("/scenarios", json=scenario_body()).json()
        attempt_id = new_attempt(client, scenario["id"])["id"]
        add_rounds(client, attempt_id, 2)
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE rounds DROP COLUMN reply_source")
        assert upgrade_schema(engine) == ["rounds.reply_source"]
    finally:
        engine.dispose()
    with TestClient(create_app(url)) as client:
        rounds = client.get(f"/attempts/{attempt_id}").json()["rounds"]
    assert [r["reply_source"] for r in rounds] == ["scripted", "scripted"]


def test_a_new_database_fills_reply_source_for_older_code(tmp_path: Path) -> None:
    """A rollback runs code that doesn't know the column: its INSERT still works."""
    url = f"sqlite:///{tmp_path / 'new.db'}"
    with TestClient(create_app(url)) as client:
        scenario = client.post("/scenarios", json=scenario_body()).json()
        attempt_id = new_attempt(client, scenario["id"])["id"]
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO rounds (attempt_id, number, user_message, created_at) "
                f"VALUES ({attempt_id}, 1, 'old code', '2026-12-01 10:00:00')"
            )
    finally:
        engine.dispose()
    with TestClient(create_app(url)) as client:
        [rnd] = client.get(f"/attempts/{attempt_id}").json()["rounds"]
    assert rnd["reply_source"] == "scripted"
