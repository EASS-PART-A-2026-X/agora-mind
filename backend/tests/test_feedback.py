"""Coach feedback, with the AI service faked by httpx.MockTransport."""

import json
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session, select

from app import ai_client
from app.ai_client import AIClient, get_ai_client
from app.db import make_engine
from app.main import create_app
from app.models import Attempt, AttemptFeedback, Round, RoundOffer
from tests.conftest import item_body, scenario_body
from tests.test_attempts import add_rounds, new_attempt, set_limits

# Rate: MORE 100 -> 150, floor 110, hidden limit 130.
# Coaching: CUSTOM "sessions", MORE 2 -> 5, floor 3, hidden limit 4.
LIMITS = [130.0, 4.0]
FEEDBACK_TIMEOUT = {"connect": 2.0, "read": 30.0, "write": 5.0, "pool": 2.0}


def review(numbers=(1, 2, 3)) -> dict:
    return {
        "rounds": [
            {"number": n, "tactic": "QUESTION", "note": "You asked first."}
            for n in numbers
        ],
        "strengths": ["You asked questions."],
        "missed": ["Give a reason for your number."],
        "next_try": "Hold your position a little longer.",
        "model": "test-model",
    }


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    waits: list[float] = []
    monkeypatch.setattr(ai_client, "sleep", waits.append)
    return waits


@pytest.fixture
def scen(client: TestClient) -> dict:
    body = scenario_body(
        counterpart="the client",
        kind="FREELANCE",
        items=[
            item_body(
                name="Rate", start_value=100, target_value=150, walk_away_value=110
            ),
            item_body(
                name="Coaching",
                unit="CUSTOM",
                unit_label="sessions",
                start_value=2,
                target_value=5,
                walk_away_value=3,
            ),
        ],
    )
    data = client.post("/scenarios", json=body).json()
    set_limits(client, data["id"], LIMITS)
    sid = data["id"]
    client.post(f"/scenarios/{sid}/arguments", json={"text": "I ship on time"})
    client.post(
        f"/scenarios/{sid}/arguments",
        json={"text": "Clients renew with me", "priority": "LEAD"},
    )
    return data


@pytest.fixture
def closed(client: TestClient, scen: dict) -> dict:
    """A DEAL after 3 rounds (the default fake AI rates STRONG, so rounds
    2 and 3 each climb two steps)."""
    attempt = new_attempt(client, scen["id"])
    add_rounds(client, attempt["id"], 3)
    r = client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "DEAL"})
    assert r.status_code == 200
    return r.json()


@pytest.fixture
def fake_ai(client: TestClient):
    """fake_ai(handler) routes the backend's ai-service calls to handler."""
    calls: list[httpx.Request] = []

    def install(handler):
        def recording(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return handler(request)

        client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
            "http://ai-service", transport=httpx.MockTransport(recording)
        )
        return calls

    yield install
    client.app.dependency_overrides.pop(get_ai_client, None)


def ok(body=None):
    return lambda request: httpx.Response(200, json=body or review())


def ask(client, attempt_id):
    return client.post(f"/attempts/{attempt_id}/feedback")


def stored(client, attempt_id) -> list[AttemptFeedback]:
    with Session(client.app.state.engine) as db:
        return list(
            db.exec(
                select(AttemptFeedback).where(AttemptFeedback.attempt_id == attempt_id)
            ).all()
        )


def raise_(exc_type):
    def handler(request):
        raise exc_type("fake failure", request=request)

    return handler


# --- success ---


def test_success_stores_and_returns_201(client, closed, fake_ai):
    calls = fake_ai(ok())
    r = ask(client, closed["id"])
    assert r.status_code == 201
    data = r.json()
    expected = {k: v for k, v in review().items()}
    assert {k: data[k] for k in expected} == expected
    assert data["attempt_id"] == closed["id"]
    assert data["created_at"].endswith("Z")
    assert len(calls) == 1
    assert client.get(f"/attempts/{closed['id']}/feedback").json() == data
    assert len(stored(client, closed["id"])) == 1


def test_the_request_body_is_exactly_this(client, closed, fake_ai):
    calls = fake_ai(ok())
    ask(client, closed["id"])
    [call] = calls
    assert (call.method, call.url.path) == ("POST", "/feedback")
    messages = [r["counterpart_message"] for r in closed["rounds"]]
    assert json.loads(call.content) == {
        "counterpart": "the client",
        "kind_label": "Freelance",
        "difficulty": "MEDIUM",
        "outcome": "DEAL",
        "items": [
            {
                "name": "Rate",
                "direction": "MORE",
                "now_text": "100",
                "floor_text": "110",
                "target_text": "150",
                "agreed_text": "120",
                "verdict": "LEFT_ON_TABLE",
            },
            {
                "name": "Coaching",
                "direction": "MORE",
                "now_text": "2 sessions",
                "floor_text": "3 sessions",
                "target_text": "5 sessions",
                "agreed_text": "3 sessions",
                "verdict": "LEFT_ON_TABLE",
            },
        ],
        "arguments": [
            {"text": "Clients renew with me", "main": True},
            {"text": "I ship on time", "main": False},
        ],
        "rounds": [
            {
                "number": 1,
                "user_message": "msg 1",
                "counterpart_message": messages[0],
                "offers_text": "Rate 100, Coaching 2 sessions",
                "assessment": "none",
                "argument_strength": None,
                "moved": False,
            },
            {
                "number": 2,
                "user_message": "msg 2",
                "counterpart_message": messages[1],
                "offers_text": "Rate 110, Coaching 2 sessions",
                "assessment": "assessed",
                "argument_strength": "STRONG",
                "moved": True,
            },
            {
                "number": 3,
                "user_message": "msg 3",
                "counterpart_message": messages[2],
                "offers_text": "Rate 120, Coaching 3 sessions",
                "assessment": "assessed",
                "argument_strength": "STRONG",
                "moved": True,
            },
        ],
    }


def test_the_body_never_holds_a_hidden_value(client, closed, fake_ai):
    calls = fake_ai(ok())
    ask(client, closed["id"])
    text = calls[0].content.decode()
    for key in ("hidden_limit", "gap_to_limit", "target_was_reachable"):
        assert key not in text
    assert "130" not in text  # Rate's hidden limit
    # Rate's gap to it (130 - 120 = 10) must not appear as a number of its
    # own; a plain substring check cannot work because "10" sits inside
    # "100" and "110".
    assert "10" not in re.findall(r"\d+", text)


def test_no_deal_sends_empty_agreed_texts(client, scen, fake_ai):
    attempt = new_attempt(client, scen["id"])
    add_rounds(client, attempt["id"], 1)
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "NO_DEAL"})
    calls = fake_ai(ok(review(numbers=(1,))))
    assert ask(client, attempt["id"]).status_code == 201
    body = json.loads(calls[0].content)
    assert body["outcome"] == "NO_DEAL"
    assert [(i["agreed_text"], i["verdict"]) for i in body["items"]] == [
        ("", "NO_DEAL"),
        ("", "NO_DEAL"),
    ]


def test_a_new_feedback_replaces_the_old_one(client, closed, fake_ai):
    fake_ai(ok())
    first = ask(client, closed["id"]).json()
    fake_ai(ok({**review(), "next_try": "Something else.", "model": "google:x"}))
    second = ask(client, closed["id"]).json()
    assert second["next_try"] == "Something else."
    assert second["model"] == "google:x"
    assert second["created_at"] >= first["created_at"]
    assert len(stored(client, closed["id"])) == 1
    assert client.get(f"/attempts/{closed['id']}/feedback").json() == second


def test_an_older_round_sends_empty_texts(client, scen, fake_ai):
    attempt = new_attempt(client, scen["id"])
    add_rounds(client, attempt["id"], 1)
    with Session(client.app.state.engine) as db:  # a round from before offers
        old = db.exec(select(Round).where(Round.attempt_id == attempt["id"])).one()
        for offer in db.exec(select(RoundOffer).where(RoundOffer.round_id == old.id)):
            db.delete(offer)
        old.counterpart_message = None
        db.add(old)
        db.commit()
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "NO_DEAL"})
    calls = fake_ai(ok(review(numbers=(1,))))
    assert ask(client, attempt["id"]).status_code == 201
    [rnd] = json.loads(calls[0].content)["rounds"]
    assert (rnd["counterpart_message"], rnd["offers_text"]) == ("", "")


def test_feedback_timeouts_are_explicit(client, closed, fake_ai):
    calls = fake_ai(ok())
    ask(client, closed["id"])
    assert calls[0].extensions["timeout"] == FEEDBACK_TIMEOUT
    timeout = ai_client.FEEDBACK_TIMEOUT
    assert (timeout.connect, timeout.read, timeout.write, timeout.pool) == (
        2.0,
        30.0,
        5.0,
        2.0,
    )


# --- failures: 503 or 502, nothing stored ---


def assert_failed(client, response, attempt_id, code):
    assert response.status_code == code
    detail = {
        503: "AI service unavailable",
        502: "AI service returned invalid output",
    }[code]
    assert response.json() == {"detail": detail}
    assert stored(client, attempt_id) == []


def test_refused_is_503_after_3_calls(client, closed, fake_ai, no_wait):
    calls = fake_ai(raise_(httpx.ConnectError))
    assert_failed(client, ask(client, closed["id"]), closed["id"], 503)
    assert len(calls) == 3
    assert no_wait == [0.5, 1.0]


def test_read_timeout_is_503_after_3_calls(client, closed, fake_ai):
    calls = fake_ai(raise_(httpx.ReadTimeout))
    assert_failed(client, ask(client, closed["id"]), closed["id"], 503)
    assert len(calls) == 3


def test_503_504_then_success_is_201_after_3_calls(client, closed, fake_ai, no_wait):
    answers = iter([httpx.Response(503), httpx.Response(504)])

    def handler(request):
        return next(answers, None) or httpx.Response(200, json=review())

    calls = fake_ai(handler)
    r = ask(client, closed["id"])
    assert r.status_code == 201
    assert len(calls) == 3
    assert no_wait == [0.5, 1.0]
    assert len(stored(client, closed["id"])) == 1


@pytest.mark.parametrize(
    ("ai_status", "code"), [(500, 503), (429, 503), (502, 502), (422, 502)]
)
def test_other_statuses_are_not_retried(client, closed, fake_ai, ai_status, code):
    calls = fake_ai(lambda request: httpx.Response(ai_status))
    assert_failed(client, ask(client, closed["id"]), closed["id"], code)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b"not json", id="not-json"),
        pytest.param(json.dumps({**review(), "strengths": []}).encode(), id="empty"),
        pytest.param(
            json.dumps({k: v for k, v in review().items() if k != "model"}).encode(),
            id="no-model",
        ),
        pytest.param(
            json.dumps(
                {
                    **review(),
                    "rounds": [
                        {"number": n, "tactic": "BLUFF", "note": "x"} for n in (1, 2, 3)
                    ],
                }
            ).encode(),
            id="bad-tactic",
        ),
    ],
)
def test_a_broken_body_is_502(client, closed, fake_ai, body):
    calls = fake_ai(lambda request: httpx.Response(200, content=body))
    assert_failed(client, ask(client, closed["id"]), closed["id"], 502)
    assert len(calls) == 1


@pytest.mark.parametrize("numbers", [(1, 2), (1, 2, 4), (3, 2, 1)])
def test_mismatched_round_numbers_are_502(client, closed, fake_ai, numbers):
    fake_ai(ok(review(numbers=numbers)))
    assert_failed(client, ask(client, closed["id"]), closed["id"], 502)


def test_active_is_409_with_no_call(client, scen, fake_ai):
    attempt = new_attempt(client, scen["id"])
    add_rounds(client, attempt["id"], 1)
    calls = fake_ai(ok())
    r = ask(client, attempt["id"])
    assert r.status_code == 409
    assert r.json() == {
        "detail": f"Attempt {attempt['id']} is still ACTIVE; close it to get feedback"
    }
    assert calls == []


def test_no_rounds_is_409_with_no_call(client, scen, fake_ai):
    attempt = new_attempt(client, scen["id"])
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "NO_DEAL"})
    calls = fake_ai(ok())
    r = ask(client, attempt["id"])
    assert r.status_code == 409
    assert r.json() == {"detail": f"Attempt {attempt['id']} has no rounds to review"}
    assert calls == []


def test_without_ai_service_url_it_is_503_with_no_call(client, closed):
    client.app.dependency_overrides.pop(get_ai_client)  # no AI service at all
    assert_failed(client, ask(client, closed["id"]), closed["id"], 503)


def test_unknown_attempt_is_404(client, fake_ai):
    calls = fake_ai(ok())
    for r in (ask(client, 999), client.get("/attempts/999/feedback")):
        assert r.status_code == 404
        assert r.json() == {"detail": "Attempt 999 not found"}
    assert calls == []


def test_deleted_during_the_call_is_404_and_stores_nothing(client, closed, fake_ai):
    def delete_then_answer(request):
        client.delete(f"/attempts/{closed['id']}")
        return httpx.Response(200, json=review())

    fake_ai(delete_then_answer)
    r = ask(client, closed["id"])
    assert r.status_code == 404
    assert stored(client, closed["id"]) == []


# --- reading and deleting ---


def test_get_before_any_feedback_is_404(client, closed):
    r = client.get(f"/attempts/{closed['id']}/feedback")
    assert r.status_code == 404
    assert r.json() == {
        "detail": f"There is no feedback for attempt {closed['id']} yet"
    }


def test_deleting_the_attempt_deletes_its_feedback(client, closed, fake_ai):
    fake_ai(ok())
    ask(client, closed["id"])
    assert client.delete(f"/attempts/{closed['id']}").status_code == 204
    assert stored(client, closed["id"]) == []
    with Session(client.app.state.engine) as db:
        assert db.get(Attempt, closed["id"]) is None


def test_an_older_database_gets_the_table(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)):
        pass
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE attempt_feedback")
    finally:
        engine.dispose()
    with TestClient(create_app(url)) as client:
        scenario = client.post("/scenarios", json=scenario_body()).json()
        attempt_id = new_attempt(client, scenario["id"])["id"]
        r = client.get(f"/attempts/{attempt_id}/feedback")
    assert r.status_code == 404  # the table exists again; there is just no row


def test_the_body_carries_each_rounds_assessment(client, scen, fake_ai):
    """Rounds sent with the AI on: round 2 is rated STRONG and moves (EASY)."""
    client.patch(f"/scenarios/{scen['id']}", json={"difficulty": "EASY"})

    def during_the_try(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/assess":
            return httpx.Response(200, json={"strength": "STRONG", "basis": "TRADE"})
        return httpx.Response(200, json={"message": "Fine. Rate 100."})

    fake_ai(during_the_try)
    attempt = new_attempt(client, scen["id"])
    add_rounds(client, attempt["id"], 2)
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "NO_DEAL"})
    calls = fake_ai(ok(review(numbers=(1, 2))))
    calls.clear()
    assert ask(client, attempt["id"]).status_code == 201
    rounds = json.loads(calls[0].content)["rounds"]
    assert [(r["assessment"], r["argument_strength"], r["moved"]) for r in rounds] == [
        ("none", None, False),
        ("assessed", "STRONG", True),
    ]


def test_an_older_round_sends_its_migrated_values(client, scen, fake_ai):
    attempt = new_attempt(client, scen["id"])
    add_rounds(client, attempt["id"], 2)
    with Session(client.app.state.engine) as db:  # as the upgrade leaves it
        db.exec(
            text(
                "UPDATE rounds SET argument_strength = NULL, argument_moved = 0, "
                "assessment = CASE WHEN number = 1 THEN 'none' "
                "ELSE 'unavailable' END "
                f"WHERE attempt_id = {attempt['id']}"
            )
        )
        db.commit()
    client.post(f"/attempts/{attempt['id']}/close", json={"outcome": "NO_DEAL"})
    calls = fake_ai(ok(review(numbers=(1, 2))))
    assert ask(client, attempt["id"]).status_code == 201
    rounds = json.loads(calls[0].content)["rounds"]
    assert [(r["assessment"], r["argument_strength"], r["moved"]) for r in rounds] == [
        ("none", None, False),
        ("unavailable", None, False),
    ]
