from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app.counterpart import ROUNDS_TO_LIMIT
from app.limits import item_verdict
from app.models import (
    AgreedValue,
    Difficulty,
    Direction,
    ItemVerdict,
    Round,
    RoundOffer,
    ScenarioItem,
)
from app.routers.attempts import NO_OFFER, TERMS_REFUSED
from tests.conftest import item_body, scenario_body

# Fixed limits written straight into the database, so every number is known.
# MORE item: start 100, target 150, limit 130.  LESS item: start 500,
# target 400, limit 440.
MORE_START, MORE_TARGET, MORE_LIMIT = 100.0, 150.0, 130.0
LESS_START, LESS_TARGET, LESS_LIMIT = 500.0, 400.0, 440.0
# The offer ladder's values for these items (MEDIUM: a STRONG round earns
# two ladder steps, so round n sits at step 2 * (n - 1), capped at 5; the
# limit is reached at round 4), index 0 is round 1. Written out by hand so
# the tests do not trust the code.
MORE_OFFERS = [100.0, 110.0, 120.0, 130.0, 130.0, 130.0, 130.0, 130.0, 130.0, 130.0]
LESS_OFFERS = [500.0, 480.0, 460.0, 440.0, 440.0, 440.0, 440.0, 440.0, 440.0, 440.0]

DEAL = {"outcome": "DEAL"}
NO_DEAL = {"outcome": "NO_DEAL"}


# --- helpers and fixtures ---


def keys_anywhere(data: Any) -> set[str]:
    if isinstance(data, dict):
        found = set(data)
        for value in data.values():
            found |= keys_anywhere(value)
        return found
    if isinstance(data, list):
        found: set[str] = set()
        for value in data:
            found |= keys_anywhere(value)
        return found
    return set()


def set_limits(client: TestClient, scenario_id: int, limits: list[float]) -> None:
    with Session(client.app.state.engine) as db:
        items = db.exec(
            select(ScenarioItem)
            .where(ScenarioItem.scenario_id == scenario_id)
            .order_by(col(ScenarioItem.position))
        ).all()
        for item, limit in zip(items, limits, strict=True):
            item.hidden_limit = limit
            db.add(item)
        db.commit()


def _pinned_scenario(client: TestClient, difficulty: str) -> dict:
    """A scenario with one MORE item and one LESS item, limits pinned."""
    body = scenario_body(
        difficulty=difficulty,
        items=[
            item_body(name="Rate", start_value=MORE_START, target_value=MORE_TARGET),
            item_body(
                name="Price",
                direction="LESS",
                start_value=LESS_START,
                target_value=LESS_TARGET,
            ),
        ],
    )
    response = client.post("/scenarios", json=body)
    assert response.status_code == 201
    data = response.json()
    set_limits(client, data["id"], [MORE_LIMIT, LESS_LIMIT])
    return data


@pytest.fixture
def scen(client: TestClient) -> dict:
    return _pinned_scenario(client, "MEDIUM")


@pytest.fixture
def hard_scen(client: TestClient) -> dict:
    """The same pinned scenario, HARD: 10 rounds, for tests that need
    more than the MEDIUM cap of 5."""
    return _pinned_scenario(client, "HARD")


@pytest.fixture
def hard_attempt(client: TestClient, hard_scen: dict) -> dict:
    return new_attempt(client, hard_scen["id"])


def new_attempt(client: TestClient, scenario_id: int) -> dict:
    response = client.post(f"/scenarios/{scenario_id}/attempts")
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def attempt(client: TestClient, scen: dict) -> dict:
    return new_attempt(client, scen["id"])


def add_rounds(client: TestClient, attempt_id: int, n: int, tag: str = "msg"):
    for i in range(n):
        response = client.post(
            f"/attempts/{attempt_id}/rounds", json={"user_message": f"{tag} {i + 1}"}
        )
        assert response.status_code == 201, response.text


def offer_values(round_json: dict) -> list[float]:
    return [o["value"] for o in round_json["counterpart_offer"]]


def latest_round(client: TestClient, attempt_id: int) -> dict:
    return client.get(f"/attempts/{attempt_id}").json()["rounds"][-1]


def close(client: TestClient, attempt_id: int, body: dict):
    return client.post(f"/attempts/{attempt_id}/close", json=body)


# --- create and read ---


def test_create_attempt(client: TestClient, scen: dict) -> None:
    response = client.post(f"/scenarios/{scen['id']}/attempts")
    assert response.status_code == 201
    data = response.json()
    assert data["scenario_id"] == scen["id"]
    assert data["status"] == "ACTIVE"
    assert data["parent_attempt_id"] is None
    assert data["forked_at_round"] is None
    assert data["closed_at"] is None
    assert data["rounds"] == []
    assert data["rounds_used"] == 0
    assert data["max_rounds"] == 5  # MEDIUM: 5 rounds (note 8)
    assert data["created_at"].endswith("Z")
    assert client.get(f"/attempts/{data['id']}").json() == data


@pytest.mark.parametrize(
    ("difficulty", "max_rounds"), [("EASY", 3), ("MEDIUM", 5), ("HARD", 10)]
)
def test_max_rounds_come_from_difficulty(
    client: TestClient, difficulty: str, max_rounds: int
) -> None:
    """Note 8: the difficulty sets the number of rounds — Easy 3,
    Medium 5, Hard 10 — and the limit is enforced at that count."""
    scen = _pinned_scenario(client, difficulty)
    attempt = new_attempt(client, scen["id"])
    assert attempt["max_rounds"] == max_rounds
    add_rounds(client, attempt["id"], max_rounds)
    response = client.post(
        f"/attempts/{attempt['id']}/rounds", json={"user_message": "one more"}
    )
    assert response.status_code == 409
    assert f"{max_rounds} rounds" in response.json()["detail"]
    assert client.get(f"/attempts/{attempt['id']}").json()["rounds_used"] == max_rounds


def test_create_attempt_unknown_scenario_is_404(client: TestClient) -> None:
    assert client.post("/scenarios/9999/attempts").status_code == 404


def test_attempt_locks_the_scenario(client: TestClient, attempt, scen) -> None:
    """Kind, difficulty and items lock; the title may still change (R0)."""
    response = client.patch(f"/scenarios/{scen['id']}", json={"kind": "PURCHASE"})
    assert response.status_code == 409
    assert client.delete(f"/scenarios/{scen['id']}").status_code == 409
    response = client.patch(f"/scenarios/{scen['id']}", json={"title": "X"})
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/attempts/9999"),
        ("post", "/attempts/9999/rounds"),
        ("post", "/attempts/9999/fork"),
        ("post", "/attempts/9999/close"),
        ("get", "/attempts/9999/outcome"),
        ("delete", "/attempts/9999"),
    ],
)
def test_unknown_attempt_is_404(client: TestClient, method: str, path: str) -> None:
    bodies = {
        "/rounds": {"user_message": "hi"},
        "/fork": {"from_round": 1, "user_message": "hi"},
        "/close": {"outcome": "NO_DEAL"},
    }
    body = next((b for suffix, b in bodies.items() if path.endswith(suffix)), None)
    kwargs = {"json": body} if body else {}
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 404
    assert response.json()["detail"] == "Attempt 9999 not found"


def test_list_filters_by_scenario_and_paginates(client: TestClient, scen) -> None:
    other = client.post("/scenarios", json=scenario_body(title="Other")).json()
    mine = [new_attempt(client, scen["id"])["id"] for _ in range(3)]
    theirs = new_attempt(client, other["id"])["id"]
    add_rounds(client, mine[0], 2)

    everything = client.get("/attempts").json()
    assert [a["id"] for a in everything] == sorted([*mine, theirs])
    filtered = client.get("/attempts", params={"scenario_id": scen["id"]}).json()
    assert [a["id"] for a in filtered] == mine
    assert filtered[0]["rounds_used"] == 2
    assert [r["number"] for r in filtered[0]["rounds"]] == [1, 2]

    page = client.get(
        "/attempts", params={"scenario_id": scen["id"], "offset": 1, "limit": 1}
    ).json()
    assert [a["id"] for a in page] == [mine[1]]
    assert client.get("/attempts", params={"scenario_id": 9999}).json() == []


@pytest.mark.parametrize(
    "params", [{"offset": -1}, {"limit": 0}, {"limit": 101}, {"scenario_id": "x"}]
)
def test_list_rejects_bad_query(client: TestClient, params: dict) -> None:
    assert client.get("/attempts", params=params).status_code == 422


# --- rounds ---


def test_rounds_are_numbered_by_the_server(client: TestClient, attempt) -> None:
    for n in (1, 2, 3):
        response = client.post(
            f"/attempts/{attempt['id']}/rounds", json={"user_message": f"  m{n}  "}
        )
        assert response.status_code == 201
        data = response.json()
        assert data["number"] == n
        assert data["user_message"] == f"m{n}"
        assert data["counterpart_message"]  # the fake AI's reply
    got = client.get(f"/attempts/{attempt['id']}").json()
    assert [r["number"] for r in got["rounds"]] == [1, 2, 3]
    assert got["rounds_used"] == 3


def test_round_11_is_409(client: TestClient, hard_attempt) -> None:
    add_rounds(client, hard_attempt["id"], 10)
    response = client.post(
        f"/attempts/{hard_attempt['id']}/rounds", json={"user_message": "one more"}
    )
    assert response.status_code == 409
    assert "10 rounds" in response.json()["detail"]
    got = client.get(f"/attempts/{hard_attempt['id']}").json()
    assert got["rounds_used"] == 10
    assert got["status"] == "ACTIVE"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"user_message": ""},
        {"user_message": "   "},
        {"user_message": "x" * 2001},
        {"user_message": None},
        {"user_message": "hi", "number": 3},
        {"user_message": "hi", "counterpart_message": "ok"},
    ],
)
def test_round_rejects_invalid_body(client: TestClient, attempt, body) -> None:
    response = client.post(f"/attempts/{attempt['id']}/rounds", json=body)
    assert response.status_code == 422
    assert client.get(f"/attempts/{attempt['id']}").json()["rounds_used"] == 0


# The offer ladder's values for these items on HARD (limit at round 5: a
# STRONG round earns two of the 7 ladder steps), index 0 is round 1.
# Written out by hand so the tests do not trust the code.
MORE_OFFERS_HARD = [
    100.0,
    100.0,
    110.0,
    120.0,
    130.0,
    130.0,
    130.0,
    130.0,
    130.0,
    130.0,
]
LESS_OFFERS_HARD = [
    500.0,
    490.0,
    470.0,
    450.0,
    440.0,
    440.0,
    440.0,
    440.0,
    440.0,
    440.0,
]


def test_every_round_has_a_reply_and_one_offer_per_item(
    client: TestClient, scen, attempt
) -> None:
    """MEDIUM: all 5 rounds (the cap) follow the hand-written ladder."""
    item_ids = [i["id"] for i in scen["items"]]  # in position order
    for n in range(1, 6):
        response = client.post(
            f"/attempts/{attempt['id']}/rounds", json={"user_message": f"try {n}"}
        )
        assert response.status_code == 201
        data = response.json()
        assert isinstance(data["counterpart_message"], str)
        assert data["counterpart_message"].strip()
        assert [o["item_id"] for o in data["counterpart_offer"]] == item_ids
        assert set(data["counterpart_offer"][0]) == {
            "item_id",
            "value",
            "above_floor",
        }
        assert offer_values(data) == [MORE_OFFERS[n - 1], LESS_OFFERS[n - 1]]
    # GET returns the same rounds, offers included.
    rounds = client.get(f"/attempts/{attempt['id']}").json()["rounds"]
    assert [offer_values(r) for r in rounds] == [
        list(pair) for pair in zip(MORE_OFFERS, LESS_OFFERS, strict=True)
    ][:5]


def test_every_round_on_hard_follows_the_ladder_and_ends_at_the_limit(
    client: TestClient, hard_scen, hard_attempt, monkeypatch
) -> None:
    """HARD: all 10 rounds follow the hand-written ladder; the limit is
    reached at round 5 (a STRONG round earns two of the 7 ladder steps),
    and the final line appears only then."""
    from app.routers import attempts as attempts_router

    # A roll of 0.0: every STRONG rating moves them, so each round climbs.
    monkeypatch.setattr(attempts_router, "move_roll", lambda *args: 0.0)
    item_ids = [i["id"] for i in hard_scen["items"]]  # in position order
    for n in range(1, 11):
        response = client.post(
            f"/attempts/{hard_attempt['id']}/rounds",
            json={"user_message": f"try {n}"},
        )
        assert response.status_code == 201
        data = response.json()
        assert isinstance(data["counterpart_message"], str)
        assert data["counterpart_message"].strip()
        assert [o["item_id"] for o in data["counterpart_offer"]] == item_ids
        assert offer_values(data) == [
            MORE_OFFERS_HARD[n - 1],
            LESS_OFFERS_HARD[n - 1],
        ]
    rounds = client.get(f"/attempts/{hard_attempt['id']}").json()["rounds"]
    assert [offer_values(r) for r in rounds] == [
        list(pair) for pair in zip(MORE_OFFERS_HARD, LESS_OFFERS_HARD, strict=True)
    ]
    assert "This is as far as I can go." in rounds[4]["counterpart_message"]
    assert "This is as far as I can go." not in rounds[3]["counterpart_message"]


def test_offers_follow_item_position_not_insertion(client: TestClient) -> None:
    """Items are listed in position order; offers follow the same order."""
    body = scenario_body(
        items=[
            item_body(name=name, start_value=10 * k, target_value=10 * k + 50)
            for k, name in enumerate(["A", "B", "C", "D"], start=1)
        ]
    )
    scen = client.post("/scenarios", json=body).json()
    a = new_attempt(client, scen["id"])
    data = client.post(
        f"/attempts/{a['id']}/rounds", json={"user_message": "hi"}
    ).json()
    assert [o["item_id"] for o in data["counterpart_offer"]] == [
        i["id"] for i in scen["items"]
    ]


def _db_limits(client: TestClient, scenario_id: int) -> dict[int, ScenarioItem]:
    with Session(client.app.state.engine) as db:
        rows = db.exec(
            select(ScenarioItem).where(ScenarioItem.scenario_id == scenario_id)
        ).all()
        return {row.id: row for row in rows}


def test_seed_offers_never_go_beyond_the_hidden_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Up to each seed's round cap (EASY 3, MEDIUM 5, HARD 10): offers stay
    between start and limit, never worsen, and reach the limit exactly at
    the first round whose climbs cover the ladder — round 3 on EASY, 4 on
    MEDIUM, 5 on HARD, since a STRONG round earns two steps. Seeds are only
    read here (attempts on an in-memory database), never edited. The roll is
    pinned to 0.0 so every STRONG rating moves, whatever the scenario id."""
    from app.routers import attempts as attempts_router

    monkeypatch.setattr(attempts_router, "move_roll", lambda *args: 0.0)
    seeds = client.get("/scenarios").json()
    assert len(seeds) == 10
    for seed in seeds:
        items = _db_limits(client, seed["id"])
        a = new_attempt(client, seed["id"])
        max_rounds = a["max_rounds"]
        n = min(10, max_rounds)
        add_rounds(client, a["id"], n)
        rounds = client.get(f"/attempts/{a['id']}").json()["rounds"]
        steps_to_limit = ROUNDS_TO_LIMIT[Difficulty(seed["difficulty"])] - 1
        # Round 1 never climbs; each STRONG round after it earns two steps.
        reach = 1 + (steps_to_limit + 1) // 2
        for item_id, item in items.items():
            more = item.direction == Direction.MORE
            values = [
                next(
                    o["value"]
                    for o in r["counterpart_offer"]
                    if o["item_id"] == item_id
                )
                for r in rounds
            ]
            assert values[0] == item.start_value
            for value in values:
                if more:
                    assert item.start_value <= value <= item.hidden_limit
                else:
                    assert item.hidden_limit <= value <= item.start_value
            pairs = zip(values, values[1:], strict=False)
            assert all((b >= a_) if more else (b <= a_) for a_, b in pairs)
            if reach <= n:
                assert values[reach - 1] == item.hidden_limit
                assert all(v != item.hidden_limit for v in values[: reach - 1])
            else:
                # The cap ends the try before the ladder reaches the limit.
                assert all(v != item.hidden_limit for v in values)


def test_round_of_500_chars_is_accepted(client: TestClient, attempt) -> None:
    response = client.post(
        f"/attempts/{attempt['id']}/rounds",
        json={"user_message": "Rate " * 99 + "terms"},
    )
    assert response.status_code == 201


@pytest.mark.parametrize("outcome", ["DEAL", "NO_DEAL"])
def test_round_on_closed_attempt_is_409(client, scen, attempt, outcome) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs at least one round
    body = {"outcome": outcome}
    assert close(client, attempt["id"], body).status_code == 200
    response = client.post(
        f"/attempts/{attempt['id']}/rounds", json={"user_message": "late"}
    )
    assert response.status_code == 409
    assert outcome in response.json()["detail"]


@pytest.mark.parametrize("method", ["patch", "delete", "put"])
def test_rounds_have_no_edit_or_delete(client: TestClient, attempt, method) -> None:
    add_rounds(client, attempt["id"], 1)
    response = getattr(client, method)(f"/attempts/{attempt['id']}/rounds/1")
    assert response.status_code in (404, 405)


# --- fork ---


def set_counterpart_messages(client: TestClient, attempt_id: int) -> None:
    """Give every round a unique reply, so a copy cannot match by accident."""
    with Session(client.app.state.engine) as db:
        for r in db.exec(select(Round).where(Round.attempt_id == attempt_id)).all():
            r.counterpart_message = f"reply {r.number}"
            db.add(r)
        db.commit()


@pytest.mark.parametrize("from_round", [1, 2, 3, 4])
def test_fork_copies_rounds_before_from_round(
    client: TestClient, scen, attempt, from_round
) -> None:
    add_rounds(client, attempt["id"], 4, tag="parent")
    set_counterpart_messages(client, attempt["id"])
    parent_before = client.get(f"/attempts/{attempt['id']}").json()

    response = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": from_round, "user_message": "  what if  "},
    )
    assert response.status_code == 201
    child = response.json()
    assert child["id"] != attempt["id"]
    assert child["scenario_id"] == scen["id"]
    assert child["status"] == "ACTIVE"
    assert child["parent_attempt_id"] == attempt["id"]
    assert child["forked_at_round"] == from_round
    assert child["rounds_used"] == from_round

    copied, new = child["rounds"][:-1], child["rounds"][-1]
    assert len(copied) == from_round - 1
    for mine, theirs in zip(copied, parent_before["rounds"], strict=False):
        assert mine["number"] == theirs["number"]
        assert mine["user_message"] == theirs["user_message"]
        assert mine["counterpart_message"] == theirs["counterpart_message"]
        assert mine["counterpart_offer"] == theirs["counterpart_offer"]
        assert mine["id"] != theirs["id"]
        assert mine["attempt_id"] == child["id"]
    assert new["number"] == from_round
    assert new["user_message"] == "what if"
    # A fresh reply from the AI, not the parent's (overwritten) one.
    assert new["counterpart_message"]
    assert new["counterpart_message"] != f"reply {from_round}"
    assert offer_values(new) == [
        MORE_OFFERS[from_round - 1],
        LESS_OFFERS[from_round - 1],
    ]

    assert client.get(f"/attempts/{attempt['id']}").json() == parent_before
    assert client.get(f"/attempts/{child['id']}").json() == child


def test_round_after_fork_continues_numbering(client: TestClient, attempt) -> None:
    add_rounds(client, attempt["id"], 5)
    child = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 2, "user_message": "alt"},
    ).json()
    response = client.post(
        f"/attempts/{child['id']}/rounds", json={"user_message": "next"}
    )
    assert response.json()["number"] == 3
    numbers = [
        r["number"] for r in client.get(f"/attempts/{child['id']}").json()["rounds"]
    ]
    assert numbers == [1, 2, 3]
    assert client.get(f"/attempts/{attempt['id']}").json()["rounds_used"] == 5


def test_fork_from_round_10_keeps_the_cap(client: TestClient, hard_attempt) -> None:
    add_rounds(client, hard_attempt["id"], 10)
    child = client.post(
        f"/attempts/{hard_attempt['id']}/fork",
        json={"from_round": 10, "user_message": "last try"},
    ).json()
    assert child["rounds_used"] == 10
    response = client.post(
        f"/attempts/{child['id']}/rounds", json={"user_message": "eleven"}
    )
    assert response.status_code == 409


def test_fork_of_a_fork(client: TestClient, attempt) -> None:
    add_rounds(client, attempt["id"], 3)
    child = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 3, "user_message": "Better timing?"},
    ).json()
    grandchild = client.post(
        f"/attempts/{child['id']}/fork",
        json={"from_round": 2, "user_message": "Could you cover travel?"},
    ).json()
    assert grandchild["parent_attempt_id"] == child["id"]
    assert [r["user_message"] for r in grandchild["rounds"]] == [
        "msg 1",
        "Could you cover travel?",
    ]


@pytest.mark.parametrize("outcome", ["DEAL", "NO_DEAL"])
def test_fork_of_closed_attempt_works(client, scen, attempt, outcome) -> None:
    add_rounds(client, attempt["id"], 3)
    body = {"outcome": outcome}
    assert close(client, attempt["id"], body).status_code == 200
    parent_before = client.get(f"/attempts/{attempt['id']}").json()
    outcome_before = client.get(f"/attempts/{attempt['id']}/outcome").json()

    response = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 2, "user_message": "again"},
    )
    assert response.status_code == 201
    child = response.json()
    assert child["status"] == "ACTIVE"
    assert child["closed_at"] is None
    assert child["rounds_used"] == 2

    assert client.get(f"/attempts/{attempt['id']}").json() == parent_before
    assert client.get(f"/attempts/{attempt['id']}/outcome").json() == outcome_before
    # The child starts with no agreed values: its outcome is not available yet.
    assert client.get(f"/attempts/{child['id']}/outcome").status_code == 409


@pytest.mark.parametrize(
    ("rounds", "from_round"),
    [(3, 0), (3, 4), (3, 11), (3, -1), (0, 1), (10, 11)],
)
def test_fork_from_round_out_of_range_is_422(
    client: TestClient, hard_attempt, rounds, from_round
) -> None:
    add_rounds(client, hard_attempt["id"], rounds)
    response = client.post(
        f"/attempts/{hard_attempt['id']}/fork",
        json={"from_round": from_round, "user_message": "Why?"},
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "from_round"]
    assert len(client.get("/attempts").json()) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"from_round": 1},
        {"user_message": "Why?"},
        {"from_round": 1, "user_message": ""},
        {"from_round": 1, "user_message": "Why?", "extra": 1},
        {"from_round": "one", "user_message": "Why?"},
    ],
)
def test_fork_rejects_invalid_body(client: TestClient, attempt, body) -> None:
    add_rounds(client, attempt["id"], 2)
    assert client.post(f"/attempts/{attempt['id']}/fork", json=body).status_code == 422


# --- close ---


def test_close_with_deal(client: TestClient, scen, attempt) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs an offer on the table
    response = close(client, attempt["id"], DEAL)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "DEAL"
    assert data["closed_at"].endswith("Z")


def test_close_with_no_deal(client: TestClient, attempt) -> None:
    response = close(client, attempt["id"], NO_DEAL)
    assert response.status_code == 200
    assert response.json()["status"] == "NO_DEAL"


@pytest.mark.parametrize("rounds", range(1, 11))
def test_deal_stores_exactly_the_latest_offers(
    client: TestClient, hard_scen, hard_attempt, rounds
) -> None:
    add_rounds(client, hard_attempt["id"], rounds)
    latest = latest_round(client, hard_attempt["id"])
    assert close(client, hard_attempt["id"], DEAL).status_code == 200

    with Session(client.app.state.engine) as db:
        stored = db.exec(
            select(AgreedValue).where(AgreedValue.attempt_id == hard_attempt["id"])
        ).all()
    assert sorted((r.item_id, r.value) for r in stored) == sorted(
        (o["item_id"], o["value"]) for o in latest["counterpart_offer"]
    )
    rows = client.get(f"/attempts/{hard_attempt['id']}/outcome").json()
    assert [r["agreed"] for r in rows] == [
        o["value"] for o in latest["counterpart_offer"]
    ]


def test_deal_after_fork_takes_the_fork_offers(client, scen, attempt) -> None:
    add_rounds(client, attempt["id"], 5)
    child = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 2, "user_message": "Better timing?"},
    ).json()
    assert close(client, child["id"], DEAL).status_code == 200
    rows = client.get(f"/attempts/{child['id']}/outcome").json()
    assert [r["agreed"] for r in rows] == [MORE_OFFERS[1], LESS_OFFERS[1]]


@pytest.mark.parametrize(
    "body",
    [
        {"outcome": "DEAL", "agreed": []},
        {"outcome": "NO_DEAL", "agreed": []},
        {"outcome": "DEAL", "agreed": [{"item_id": 1, "value": 120}]},
    ],
)
def test_agreed_in_the_close_body_is_422(client, scen, attempt, body) -> None:
    add_rounds(client, attempt["id"], 1)
    response = close(client, attempt["id"], body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "agreed"]
    assert client.get(f"/attempts/{attempt['id']}").json()["status"] == "ACTIVE"


def _tamper_offer(client: TestClient, attempt_id: int, position: int, value: float):
    """Write an offer the counterpart would never make."""
    with Session(client.app.state.engine) as db:
        latest = db.exec(
            select(Round)
            .where(Round.attempt_id == attempt_id)
            .order_by(col(Round.number).desc())
        ).first()
        offers = db.exec(
            select(RoundOffer)
            .join(ScenarioItem, col(ScenarioItem.id) == col(RoundOffer.item_id))
            .where(RoundOffer.round_id == latest.id)
            .order_by(col(ScenarioItem.position))
        ).all()
        offers[position].value = value
        db.add(offers[position])
        db.commit()


@pytest.mark.parametrize(
    ("position", "value"),
    [
        (0, MORE_LIMIT + 10),  # MORE beyond limit
        (0, MORE_TARGET),  # MORE at target, which is beyond this limit
        (1, LESS_LIMIT - 10),  # LESS beyond limit
        (1, LESS_TARGET),  # LESS at target, beyond this limit
        (0, MORE_START - 10),  # MORE worse than start
        (1, LESS_START + 10),  # LESS worse than start
    ],
)
def test_deal_on_an_offer_outside_start_and_limit_is_409_and_hides_limit(
    client: TestClient, scen, attempt, position, value
) -> None:
    """The defensive guard: whoever proposed the offer, the limits still hold."""
    add_rounds(client, attempt["id"], 3)
    _tamper_offer(client, attempt["id"], position, value)
    response = close(client, attempt["id"], DEAL)
    assert response.status_code == 409
    assert response.json() == {"detail": TERMS_REFUSED}
    assert TERMS_REFUSED == "The counterpart would not agree to these terms."
    for limit in (MORE_LIMIT, LESS_LIMIT):
        assert str(int(limit)) not in response.text
        assert str(limit) not in response.text
    # Nothing was written: still ACTIVE, and the next round's offer is fine.
    got = client.get(f"/attempts/{attempt['id']}").json()
    assert got["status"] == "ACTIVE"
    add_rounds(client, attempt["id"], 1)
    assert close(client, attempt["id"], DEAL).status_code == 200


def test_close_twice_is_409(client: TestClient, scen, attempt) -> None:
    assert close(client, attempt["id"], NO_DEAL).status_code == 200
    for body in (NO_DEAL, DEAL):
        response = close(client, attempt["id"], body)
        assert response.status_code == 409
        assert "already closed" in response.json()["detail"]
    assert client.get(f"/attempts/{attempt['id']}").json()["status"] == "NO_DEAL"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"outcome": "ACTIVE"},
        {"outcome": "MAYBE"},
        {"outcome": None},
        {"outcome": "deal"},
        {"outcome": "NO_DEAL", "extra": 1},
    ],
)
def test_close_rejects_invalid_body(client: TestClient, attempt, body) -> None:
    add_rounds(client, attempt["id"], 1)
    response = close(client, attempt["id"], body)
    assert response.status_code == 422, body
    assert client.get(f"/attempts/{attempt['id']}").json()["status"] == "ACTIVE"


def test_close_agreed_is_422_even_when_closed(client, scen, attempt) -> None:
    """The body is checked before the attempt's state."""
    assert close(client, attempt["id"], NO_DEAL).status_code == 200
    body = {"outcome": "DEAL", "agreed": [{"item_id": 9999, "value": 1}]}
    response = close(client, attempt["id"], body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "agreed"]


# --- outcome ---


def test_outcome_before_close_is_409(client: TestClient, attempt) -> None:
    response = client.get(f"/attempts/{attempt['id']}/outcome")
    assert response.status_code == 409
    assert "hidden_limit" not in response.text
    assert str(int(MORE_LIMIT)) not in response.text


@pytest.mark.parametrize(
    (
        "limits",
        "rounds",
        "limits_at_close",
        "more",
        "less",
        "more_verdict",
        "less_verdict",
    ),
    [
        # round 8 offers the limit, which is short of target -> MAXED_OUT
        ((130, 440), 8, None, 130, 440, ItemVerdict.MAXED_OUT, ItemVerdict.MAXED_OUT),
        # between start and limit -> LEFT_ON_TABLE (round 3 sits at step 4)
        (
            (130, 440),
            3,
            None,
            110,
            470,
            ItemVerdict.LEFT_ON_TABLE,
            ItemVerdict.LEFT_ON_TABLE,
        ),
        # round 1 offers start -> LEFT_ON_TABLE
        (
            (130, 440),
            1,
            None,
            100,
            500,
            ItemVerdict.LEFT_ON_TABLE,
            ItemVerdict.LEFT_ON_TABLE,
        ),
        # limit beyond target, agreed == limit -> REACHED_TARGET (checked first)
        (
            (160, 380),
            8,
            None,
            160,
            380,
            ItemVerdict.REACHED_TARGET,
            ItemVerdict.REACHED_TARGET,
        ),
        # limit beyond target, short of it at round 3 -> LEFT_ON_TABLE
        (
            (160, 380),
            3,
            None,
            130,
            440,
            ItemVerdict.LEFT_ON_TABLE,
            ItemVerdict.LEFT_ON_TABLE,
        ),
        # limit == target, agreed == limit -> REACHED_TARGET
        (
            (150, 400),
            8,
            None,
            150,
            400,
            ItemVerdict.REACHED_TARGET,
            ItemVerdict.REACHED_TARGET,
        ),
        # mixed: the LESS limit moves after the offers, so one is maxed and one
        # left on the table (the ladder alone moves both together)
        (
            (130, 440),
            8,
            (130, 430),
            130,
            440,
            ItemVerdict.MAXED_OUT,
            ItemVerdict.LEFT_ON_TABLE,
        ),
    ],
)
def test_outcome_verdicts_match_item_verdict(
    client: TestClient,
    hard_scen,
    hard_attempt,
    limits,
    rounds,
    limits_at_close,
    more,
    less,
    more_verdict,
    less_verdict,
    monkeypatch,
) -> None:
    # HARD with a roll of 0.0: every STRONG rating moves them, so the
    # offers follow the HARD ladder exactly (limit at round 5: a STRONG
    # round earns two of the 7 ladder steps).
    from app.routers import attempts as attempts_router

    monkeypatch.setattr(attempts_router, "move_roll", lambda *args: 0.0)
    set_limits(client, hard_scen["id"], list(limits))
    add_rounds(client, hard_attempt["id"], rounds)
    more_limit, less_limit = limits_at_close or limits
    if limits_at_close:
        set_limits(client, hard_scen["id"], list(limits_at_close))
    assert offer_values(latest_round(client, hard_attempt["id"])) == [more, less]
    assert close(client, hard_attempt["id"], DEAL).status_code == 200
    response = client.get(f"/attempts/{hard_attempt['id']}/outcome")
    assert response.status_code == 200
    rate, price = response.json()

    cases = [
        (rate, Direction.MORE, MORE_START, MORE_TARGET, more_limit, more, more_verdict),
        (
            price,
            Direction.LESS,
            LESS_START,
            LESS_TARGET,
            less_limit,
            less,
            less_verdict,
        ),
    ]
    for row, direction, start, target, limit, agreed, expected in cases:
        assert row["verdict"] == expected
        assert row["verdict"] == item_verdict(start, target, limit, agreed, direction)
        assert row["direction"] == direction
        assert row["start_value"] == start
        assert row["target_value"] == target
        assert row["agreed"] == agreed
        assert row["hidden_limit"] == limit
        if expected is ItemVerdict.LEFT_ON_TABLE:
            assert row["gap_to_limit"] == abs(limit - agreed)
            assert row["gap_to_limit"] > 0
        else:
            assert row["gap_to_limit"] == 0
        reachable = limit >= target if direction is Direction.MORE else limit <= target
        assert row["target_was_reachable"] is reachable


def test_outcome_no_deal(client: TestClient, scen, attempt) -> None:
    assert close(client, attempt["id"], NO_DEAL).status_code == 200
    rows = client.get(f"/attempts/{attempt['id']}/outcome").json()
    assert [r["name"] for r in rows] == ["Rate", "Price"]
    for row in rows:
        assert row["verdict"] == "NO_DEAL"
        assert row["agreed"] is None
        assert row["gap_to_limit"] is None
        assert row["target_was_reachable"] is False  # 130 < 150, 440 > 400
    assert [r["hidden_limit"] for r in rows] == [MORE_LIMIT, LESS_LIMIT]


def test_outcome_fields(client: TestClient, scen, attempt) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs an offer on the table
    close(client, attempt["id"], DEAL)
    row = client.get(f"/attempts/{attempt['id']}/outcome").json()[0]
    assert set(row) == {
        "item_id",
        "name",
        "unit",
        "unit_label",
        "direction",
        "start_value",
        "target_value",
        "walk_away_value",
        "agreed",
        "above_floor",
        "hidden_limit",
        "verdict",
        "gap_to_limit",
        "target_was_reachable",
    }


# --- the limit appears only in /outcome after close ---


def test_hidden_limit_only_in_outcome_after_close(client: TestClient, scen) -> None:
    a = new_attempt(client, scen["id"])
    responses = [
        client.get(f"/scenarios/{scen['id']}"),
        client.get("/scenarios"),
        client.post(f"/attempts/{a['id']}/rounds", json={"user_message": "one"}),
        client.post(f"/attempts/{a['id']}/rounds", json={"user_message": "two"}),
        client.get(f"/attempts/{a['id']}"),
        client.get("/attempts"),
        client.post(
            f"/attempts/{a['id']}/fork",
            json={"from_round": 2, "user_message": "Better timing?"},
        ),
        client.get(f"/attempts/{a['id']}/outcome"),  # 409 while ACTIVE
        close(client, a["id"], {"outcome": "DEAL", "agreed": []}),  # 422
        close(client, a["id"], DEAL),
        client.get(f"/attempts/{a['id']}"),
        client.get("/attempts", params={"scenario_id": scen["id"]}),
    ]
    for response in responses:
        assert response.status_code < 500
        assert "hidden_limit" not in keys_anywhere(response.json()), response.url
        assert "hidden_limit" not in response.text

    outcome = client.get(f"/attempts/{a['id']}/outcome")
    assert [r["hidden_limit"] for r in outcome.json()] == [MORE_LIMIT, LESS_LIMIT]


# --- delete ---


def test_delete_scenario_including_attempts_removes_its_fork_tree(
    client: TestClient, scen, attempt
) -> None:
    sid, aid = scen["id"], attempt["id"]
    add_rounds(client, aid, 2)
    child = client.post(
        f"/attempts/{aid}/fork", json={"from_round": 2, "user_message": "Alternative"}
    )
    assert child.status_code == 201
    cid = child.json()["id"]
    grandchild = client.post(
        f"/attempts/{cid}/fork",
        json={"from_round": 1, "user_message": "Another opening"},
    )
    assert grandchild.status_code == 201
    close(client, aid, DEAL)
    saved = client.post(
        f"/scenarios/{sid}/arguments",
        json={"text": "I have data.", "priority": "BACKUP"},
    )
    assert saved.status_code == 201

    other = client.post("/scenarios", json=scenario_body()).json()
    keep = new_attempt(client, other["id"])
    add_rounds(client, keep["id"], 1)
    before = client.get(f"/attempts/{keep['id']}").json()

    removed = client.delete(f"/scenarios/{sid}", params={"include_attempts": "true"})
    assert removed.status_code == 204
    assert client.get(f"/scenarios/{sid}").status_code == 404
    assert client.delete(f"/arguments/{saved.json()['id']}").status_code == 404
    for attempt_id in (aid, cid, grandchild.json()["id"]):
        assert client.get(f"/attempts/{attempt_id}").status_code == 404
    assert client.get(f"/attempts/{keep['id']}").json() == before

    with Session(client.app.state.engine) as db:
        kept_round = before["rounds"][0]["id"]
        assert {row.id for row in db.exec(select(Round))} == {kept_round}
        assert {row.round_id for row in db.exec(select(RoundOffer))} == {kept_round}
        assert not db.exec(select(AgreedValue)).first()


def test_delete_attempt_removes_rounds_and_offers(client: TestClient, attempt) -> None:
    add_rounds(client, attempt["id"], 3)
    round_ids = [
        r["id"] for r in client.get(f"/attempts/{attempt['id']}").json()["rounds"]
    ]
    response = client.delete(f"/attempts/{attempt['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/attempts/{attempt['id']}").status_code == 404
    with Session(client.app.state.engine) as db:
        left = db.exec(select(Round).where(Round.attempt_id == attempt["id"])).all()
        offers = db.exec(
            select(RoundOffer).where(col(RoundOffer.round_id).in_(round_ids))
        ).all()
    assert left == []
    assert offers == []


def test_delete_closed_attempt_removes_agreed_values(client, scen, attempt) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs an offer on the table
    close(client, attempt["id"], DEAL)
    assert client.delete(f"/attempts/{attempt['id']}").status_code == 204
    # With no attempts left the scenario can be edited and deleted again.
    response = client.patch(f"/scenarios/{scen['id']}", json={"title": "Free"})
    assert response.status_code == 200
    assert client.delete(f"/scenarios/{scen['id']}").status_code == 204


def test_delete_attempt_with_forks_is_409(client: TestClient, attempt) -> None:
    add_rounds(client, attempt["id"], 2)
    child = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 1, "user_message": "Better timing?"},
    ).json()
    before = client.get(f"/attempts/{attempt['id']}").json()

    response = client.delete(f"/attempts/{attempt['id']}")
    assert response.status_code == 409
    assert "has forks" in response.json()["detail"]
    assert client.get(f"/attempts/{attempt['id']}").json() == before

    assert client.delete(f"/attempts/{child['id']}").status_code == 204
    assert client.delete(f"/attempts/{attempt['id']}").status_code == 204


# --- a DEAL needs an offer on the table ---


def test_deal_with_no_rounds_is_409(client: TestClient, scen, attempt) -> None:
    response = close(client, attempt["id"], DEAL)
    assert response.status_code == 409
    assert response.json() == {"detail": "There is no offer on the table yet"}
    assert NO_OFFER == "There is no offer on the table yet"
    got = client.get(f"/attempts/{attempt['id']}").json()
    assert got["status"] == "ACTIVE"
    assert got["closed_at"] is None


def test_no_deal_with_no_rounds_is_allowed(client: TestClient, attempt) -> None:
    response = close(client, attempt["id"], NO_DEAL)
    assert response.status_code == 200
    assert response.json()["status"] == "NO_DEAL"
    assert response.json()["rounds_used"] == 0


def test_deal_on_a_round_without_offers_is_409(client, scen, attempt) -> None:
    """A round saved before offers existed (an EX1 database) offers nothing."""
    add_rounds(client, attempt["id"], 2)
    with Session(client.app.state.engine) as db:
        for row in db.exec(select(RoundOffer)).all():
            db.delete(row)
        db.commit()
    response = close(client, attempt["id"], DEAL)
    assert response.status_code == 409
    assert response.json() == {"detail": NO_OFFER}
    assert close(client, attempt["id"], NO_DEAL).status_code == 200
