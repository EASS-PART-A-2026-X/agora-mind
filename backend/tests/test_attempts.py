from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app.limits import item_verdict
from app.models import Direction, ItemVerdict, Round, ScenarioItem
from app.routers.attempts import TERMS_REFUSED
from tests.conftest import item_body, scenario_body

# Fixed limits written straight into the database, so every number is known.
# MORE item: start 100, target 150, limit 130.  LESS item: start 500,
# target 400, limit 440.
MORE_START, MORE_TARGET, MORE_LIMIT = 100.0, 150.0, 130.0
LESS_START, LESS_TARGET, LESS_LIMIT = 500.0, 400.0, 440.0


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


@pytest.fixture
def scen(client: TestClient) -> dict:
    """A scenario with one MORE item and one LESS item, limits pinned."""
    body = scenario_body(
        items=[
            item_body(name="Rate", start_value=MORE_START, target_value=MORE_TARGET),
            item_body(
                name="Price",
                direction="LESS",
                start_value=LESS_START,
                target_value=LESS_TARGET,
            ),
        ]
    )
    response = client.post("/scenarios", json=body)
    assert response.status_code == 201
    data = response.json()
    set_limits(client, data["id"], [MORE_LIMIT, LESS_LIMIT])
    return data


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


def deal(scen: dict, more: float, less: float) -> dict:
    more_id, less_id = (i["id"] for i in scen["items"])
    return {
        "outcome": "DEAL",
        "agreed": [
            {"item_id": more_id, "value": more},
            {"item_id": less_id, "value": less},
        ],
    }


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
    assert data["max_rounds"] == 10
    assert data["created_at"].endswith("Z")
    assert client.get(f"/attempts/{data['id']}").json() == data


def test_create_attempt_unknown_scenario_is_404(client: TestClient) -> None:
    assert client.post("/scenarios/9999/attempts").status_code == 404


def test_attempt_locks_the_scenario(client: TestClient, attempt, scen) -> None:
    response = client.patch(f"/scenarios/{scen['id']}", json={"title": "X"})
    assert response.status_code == 409
    assert client.delete(f"/scenarios/{scen['id']}").status_code == 409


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
        "/close": {"outcome": "NO_DEAL", "agreed": []},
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
        assert data["counterpart_message"] is None
    got = client.get(f"/attempts/{attempt['id']}").json()
    assert [r["number"] for r in got["rounds"]] == [1, 2, 3]
    assert got["rounds_used"] == 3


def test_round_11_is_409(client: TestClient, attempt) -> None:
    add_rounds(client, attempt["id"], 10)
    response = client.post(
        f"/attempts/{attempt['id']}/rounds", json={"user_message": "one more"}
    )
    assert response.status_code == 409
    assert "10 rounds" in response.json()["detail"]
    got = client.get(f"/attempts/{attempt['id']}").json()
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


def test_round_of_2000_chars_is_accepted(client: TestClient, attempt) -> None:
    response = client.post(
        f"/attempts/{attempt['id']}/rounds", json={"user_message": "x" * 2000}
    )
    assert response.status_code == 201


@pytest.mark.parametrize("outcome", ["DEAL", "NO_DEAL"])
def test_round_on_closed_attempt_is_409(client, scen, attempt, outcome) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs at least one round
    body = deal(scen, 120, 460) if outcome == "DEAL" else {"outcome": "NO_DEAL"}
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
    """EX1 has no counterpart; write replies directly to prove they are copied."""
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
        assert mine["id"] != theirs["id"]
        assert mine["attempt_id"] == child["id"]
    assert new["number"] == from_round
    assert new["user_message"] == "what if"
    assert new["counterpart_message"] is None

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


def test_fork_from_round_10_keeps_the_cap(client: TestClient, attempt) -> None:
    add_rounds(client, attempt["id"], 10)
    child = client.post(
        f"/attempts/{attempt['id']}/fork",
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
        f"/attempts/{attempt['id']}/fork", json={"from_round": 3, "user_message": "b"}
    ).json()
    grandchild = client.post(
        f"/attempts/{child['id']}/fork", json={"from_round": 2, "user_message": "c"}
    ).json()
    assert grandchild["parent_attempt_id"] == child["id"]
    assert [r["user_message"] for r in grandchild["rounds"]] == ["msg 1", "c"]


@pytest.mark.parametrize("outcome", ["DEAL", "NO_DEAL"])
def test_fork_of_closed_attempt_works(client, scen, attempt, outcome) -> None:
    add_rounds(client, attempt["id"], 3)
    body = deal(scen, 120, 460) if outcome == "DEAL" else {"outcome": "NO_DEAL"}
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
    client: TestClient, attempt, rounds, from_round
) -> None:
    add_rounds(client, attempt["id"], rounds)
    response = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": from_round, "user_message": "x"},
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "from_round"]
    assert len(client.get("/attempts").json()) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"from_round": 1},
        {"user_message": "x"},
        {"from_round": 1, "user_message": ""},
        {"from_round": 1, "user_message": "x", "extra": 1},
        {"from_round": "one", "user_message": "x"},
    ],
)
def test_fork_rejects_invalid_body(client: TestClient, attempt, body) -> None:
    add_rounds(client, attempt["id"], 2)
    assert client.post(f"/attempts/{attempt['id']}/fork", json=body).status_code == 422


# --- close ---


def test_close_with_deal(client: TestClient, scen, attempt) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs at least one round
    response = close(client, attempt["id"], deal(scen, 120, 460))
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "DEAL"
    assert data["closed_at"].endswith("Z")


def test_close_with_no_deal(client: TestClient, attempt) -> None:
    for body in ({"outcome": "NO_DEAL"}, {"outcome": "NO_DEAL", "agreed": []}):
        a = new_attempt(client, attempt["scenario_id"])
        response = close(client, a["id"], body)
        assert response.status_code == 200
        assert response.json()["status"] == "NO_DEAL"


@pytest.mark.parametrize(
    ("more", "less"),
    [
        (MORE_START, LESS_START),  # at start: inclusive
        (MORE_LIMIT, LESS_LIMIT),  # at the limit: inclusive
        (MORE_START, LESS_LIMIT),
        (MORE_LIMIT, LESS_START),
    ],
)
def test_close_accepts_edges(client: TestClient, scen, attempt, more, less) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs at least one round
    assert close(client, attempt["id"], deal(scen, more, less)).status_code == 200


@pytest.mark.parametrize(
    ("more", "less"),
    [
        (MORE_LIMIT + 10, 460),  # MORE beyond limit
        (MORE_TARGET, 460),  # MORE at target, which is beyond this limit
        (120, LESS_LIMIT - 10),  # LESS beyond limit
        (120, LESS_TARGET),  # LESS at target, beyond this limit
        (MORE_START - 10, 460),  # MORE worse than start
        (120, LESS_START + 10),  # LESS worse than start
    ],
)
def test_close_outside_start_and_limit_is_409_and_hides_limit(
    client: TestClient, scen, attempt, more, less
) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs at least one round
    response = close(client, attempt["id"], deal(scen, more, less))
    assert response.status_code == 409
    assert response.json() == {"detail": TERMS_REFUSED}
    assert TERMS_REFUSED == "The counterpart would not agree to these terms."
    for limit in (MORE_LIMIT, LESS_LIMIT):
        assert str(int(limit)) not in response.text
        assert str(limit) not in response.text
    # Nothing was written: still ACTIVE, rounds can continue.
    got = client.get(f"/attempts/{attempt['id']}").json()
    assert got["status"] == "ACTIVE"
    assert close(client, attempt["id"], deal(scen, 120, 460)).status_code == 200


def test_close_twice_is_409(client: TestClient, scen, attempt) -> None:
    assert close(client, attempt["id"], {"outcome": "NO_DEAL"}).status_code == 200
    for body in ({"outcome": "NO_DEAL"}, deal(scen, 120, 460)):
        response = close(client, attempt["id"], body)
        assert response.status_code == 409
        assert "already closed" in response.json()["detail"]
    assert client.get(f"/attempts/{attempt['id']}").json()["status"] == "NO_DEAL"


def _bad_close_bodies(scen: dict) -> list[dict]:
    more_id, less_id = (i["id"] for i in scen["items"])
    return [
        {"outcome": "DEAL", "agreed": []},
        {"outcome": "DEAL"},
        {"outcome": "DEAL", "agreed": [{"item_id": more_id, "value": 120}]},
        {
            "outcome": "DEAL",
            "agreed": [
                {"item_id": more_id, "value": 120},
                {"item_id": less_id, "value": 460},
                {"item_id": 9999, "value": 1},
            ],
        },
        {
            "outcome": "DEAL",
            "agreed": [
                {"item_id": more_id, "value": 120},
                {"item_id": more_id, "value": 121},
            ],
        },
        {
            "outcome": "DEAL",
            "agreed": [
                {"item_id": more_id, "value": 120},
                {"item_id": 9999, "value": 460},
            ],
        },
        {"outcome": "NO_DEAL", "agreed": [{"item_id": more_id, "value": 120}]},
        {"outcome": "ACTIVE", "agreed": []},
        {"outcome": "MAYBE"},
        {"outcome": None},
        {"outcome": "NO_DEAL", "extra": 1},
        {
            "outcome": "DEAL",
            "agreed": [
                {"item_id": more_id, "value": -1},
                {"item_id": less_id, "value": 460},
            ],
        },
        {
            "outcome": "DEAL",
            "agreed": [
                {"item_id": more_id, "value": 120, "unit": "CURRENCY"},
                {"item_id": less_id, "value": 460},
            ],
        },
    ]


@pytest.mark.parametrize("index", range(13))
def test_close_rejects_invalid_body(client: TestClient, scen, attempt, index) -> None:
    body = _bad_close_bodies(scen)[index]
    response = close(client, attempt["id"], body)
    assert response.status_code == 422, body
    assert client.get(f"/attempts/{attempt['id']}").json()["status"] == "ACTIVE"


def test_close_rejects_nan(client: TestClient, scen, attempt) -> None:
    more_id, less_id = (i["id"] for i in scen["items"])
    text = (
        '{"outcome": "DEAL", "agreed": ['
        f'{{"item_id": {more_id}, "value": NaN}},'
        f'{{"item_id": {less_id}, "value": 460}}]}}'
    )
    response = client.post(
        f"/attempts/{attempt['id']}/close",
        content=text,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_close_wrong_items_is_422_even_when_closed(client, scen, attempt) -> None:
    """The body is checked before the attempt's state."""
    assert close(client, attempt["id"], {"outcome": "NO_DEAL"}).status_code == 200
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
    ("more_limit", "less_limit", "more", "less", "more_verdict", "less_verdict"),
    [
        # agreed == limit, limit short of target -> MAXED_OUT
        (130, 440, 130, 440, ItemVerdict.MAXED_OUT, ItemVerdict.MAXED_OUT),
        # between start and limit -> LEFT_ON_TABLE
        (130, 440, 120, 460, ItemVerdict.LEFT_ON_TABLE, ItemVerdict.LEFT_ON_TABLE),
        # agreed == start -> LEFT_ON_TABLE
        (130, 440, 100, 500, ItemVerdict.LEFT_ON_TABLE, ItemVerdict.LEFT_ON_TABLE),
        # limit beyond target, agreed == target -> REACHED_TARGET
        (160, 380, 150, 400, ItemVerdict.REACHED_TARGET, ItemVerdict.REACHED_TARGET),
        # limit beyond target, agreed == limit -> REACHED_TARGET (checked first)
        (160, 380, 160, 380, ItemVerdict.REACHED_TARGET, ItemVerdict.REACHED_TARGET),
        # limit == target, agreed == limit -> REACHED_TARGET
        (150, 400, 150, 400, ItemVerdict.REACHED_TARGET, ItemVerdict.REACHED_TARGET),
        # mixed: one maxed, one left on the table
        (130, 440, 130, 470, ItemVerdict.MAXED_OUT, ItemVerdict.LEFT_ON_TABLE),
    ],
)
def test_outcome_verdicts_match_item_verdict(
    client: TestClient,
    scen,
    attempt,
    more_limit,
    less_limit,
    more,
    less,
    more_verdict,
    less_verdict,
) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs at least one round
    set_limits(client, scen["id"], [more_limit, less_limit])
    assert close(client, attempt["id"], deal(scen, more, less)).status_code == 200
    response = client.get(f"/attempts/{attempt['id']}/outcome")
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
    assert close(client, attempt["id"], {"outcome": "NO_DEAL"}).status_code == 200
    rows = client.get(f"/attempts/{attempt['id']}/outcome").json()
    assert [r["name"] for r in rows] == ["Rate", "Price"]
    for row in rows:
        assert row["verdict"] == "NO_DEAL"
        assert row["agreed"] is None
        assert row["gap_to_limit"] is None
        assert row["target_was_reachable"] is False  # 130 < 150, 440 > 400
    assert [r["hidden_limit"] for r in rows] == [MORE_LIMIT, LESS_LIMIT]


def test_outcome_fields(client: TestClient, scen, attempt) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs at least one round
    close(client, attempt["id"], deal(scen, 120, 460))
    row = client.get(f"/attempts/{attempt['id']}/outcome").json()[0]
    assert set(row) == {
        "item_id",
        "name",
        "unit",
        "direction",
        "start_value",
        "target_value",
        "agreed",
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
            f"/attempts/{a['id']}/fork", json={"from_round": 2, "user_message": "b"}
        ),
        client.get(f"/attempts/{a['id']}/outcome"),  # 409 while ACTIVE
        close(client, a["id"], deal(scen, MORE_LIMIT + 1, 460)),  # 409 refused
        close(client, a["id"], deal(scen, 120, 460)),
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


def test_delete_attempt_removes_rounds(client: TestClient, attempt) -> None:
    add_rounds(client, attempt["id"], 3)
    response = client.delete(f"/attempts/{attempt['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/attempts/{attempt['id']}").status_code == 404
    with Session(client.app.state.engine) as db:
        left = db.exec(select(Round).where(Round.attempt_id == attempt["id"])).all()
    assert left == []


def test_delete_closed_attempt_removes_agreed_values(client, scen, attempt) -> None:
    add_rounds(client, attempt["id"], 1)  # a DEAL needs at least one round
    close(client, attempt["id"], deal(scen, 120, 460))
    assert client.delete(f"/attempts/{attempt['id']}").status_code == 204
    # With no attempts left the scenario can be edited and deleted again.
    response = client.patch(f"/scenarios/{scen['id']}", json={"title": "Free"})
    assert response.status_code == 200
    assert client.delete(f"/scenarios/{scen['id']}").status_code == 204


def test_delete_attempt_with_forks_is_409(client: TestClient, attempt) -> None:
    add_rounds(client, attempt["id"], 2)
    child = client.post(
        f"/attempts/{attempt['id']}/fork", json={"from_round": 1, "user_message": "b"}
    ).json()
    before = client.get(f"/attempts/{attempt['id']}").json()

    response = client.delete(f"/attempts/{attempt['id']}")
    assert response.status_code == 409
    assert "has forks" in response.json()["detail"]
    assert client.get(f"/attempts/{attempt['id']}").json() == before

    assert client.delete(f"/attempts/{child['id']}").status_code == 204
    assert client.delete(f"/attempts/{attempt['id']}").status_code == 204


# --- a DEAL needs at least one round ---


def test_deal_with_no_rounds_is_409(client: TestClient, scen, attempt) -> None:
    response = close(client, attempt["id"], deal(scen, 120, 460))
    assert response.status_code == 409
    assert response.json() == {
        "detail": f"Attempt {attempt['id']} has no rounds yet; send at least one "
        "before agreeing"
    }
    got = client.get(f"/attempts/{attempt['id']}").json()
    assert got["status"] == "ACTIVE"
    assert got["closed_at"] is None


def test_no_deal_with_no_rounds_is_allowed(client: TestClient, attempt) -> None:
    response = close(client, attempt["id"], {"outcome": "NO_DEAL"})
    assert response.status_code == 200
    assert response.json()["status"] == "NO_DEAL"
    assert response.json()["rounds_used"] == 0
