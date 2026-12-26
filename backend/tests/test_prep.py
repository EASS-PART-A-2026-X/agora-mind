"""Preparation (R0): the walk-away floor, meeting time and counterpart details,
arguments, above_floor on offers and outcomes, and the summary."""

import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlmodel import Session, SQLModel, col, select

from app import limits
from app.db import make_engine, upgrade_schema
from app.main import create_app
from app.models import (
    Argument,
    ArgumentCreate,
    Difficulty,
    ItemCreate,
    ScenarioCreate,
    ScenarioItem,
)
from app.routers.scenarios import build_items
from app.seed import SEED_ARGUMENTS, SEED_SCENARIOS, seed_scenarios
from tests.conftest import item_body, scenario_body

# Pinned numbers, as in test_attempts.py. MEDIUM: a STRONG round earns two
# ladder steps, so the offer reaches the limit at round 4. MORE: start 100,
# target 150, floor 120, limit 130. LESS: start 500, target 400, floor 470,
# limit 440.
MORE_OFFERS = [100.0, 110.0, 120.0, 130.0, 130.0, 130.0]
LESS_OFFERS = [500.0, 480.0, 460.0, 440.0, 440.0, 440.0]
MORE_ABOVE = [False, False, True, True, True, True]  # floor 120
LESS_ABOVE = [False, False, True, True, True, True]  # floor 470


def set_limits(client: TestClient, scenario_id: int, values: list[float]) -> None:
    with Session(client.app.state.engine) as db:
        rows = db.exec(
            select(ScenarioItem)
            .where(ScenarioItem.scenario_id == scenario_id)
            .order_by(col(ScenarioItem.position))
        ).all()
        for row, value in zip(rows, values, strict=True):
            row.hidden_limit = value
            db.add(row)
        db.commit()


@pytest.fixture
def prep(client: TestClient) -> dict:
    body = scenario_body(
        items=[
            item_body(
                name="Rate", start_value=100, target_value=150, walk_away_value=120
            ),
            item_body(
                name="Price",
                direction="LESS",
                start_value=500,
                target_value=400,
                walk_away_value=470,
            ),
        ]
    )
    response = client.post("/scenarios", json=body)
    assert response.status_code == 201
    data = response.json()
    set_limits(client, data["id"], [130.0, 440.0])
    return data


def new_try(client: TestClient, scenario_id: int, rounds: int = 0) -> int:
    attempt_id = client.post(f"/scenarios/{scenario_id}/attempts").json()["id"]
    for n in range(rounds):
        response = client.post(
            f"/attempts/{attempt_id}/rounds", json={"user_message": f"m{n}"}
        )
        assert response.status_code == 201
    return attempt_id


def close(client: TestClient, attempt_id: int, outcome: str) -> None:
    response = client.post(f"/attempts/{attempt_id}/close", json={"outcome": outcome})
    assert response.status_code == 200, response.text


# --- the walk-away floor ---


@pytest.mark.parametrize(
    ("direction", "start", "target", "floor"),
    [
        ("MORE", 100, 200, 100),  # at start
        ("MORE", 100, 200, 200),  # at target
        ("MORE", 100, 200, 150),
        ("LESS", 500, 400, 500),  # at start
        ("LESS", 500, 400, 400),  # at target
        ("LESS", 500, 400, 450),
    ],
)
def test_floor_between_start_and_target_is_accepted(direction, start, target, floor):
    item = ItemCreate(
        **item_body(
            direction=direction,
            start_value=start,
            target_value=target,
            walk_away_value=floor,
        )
    )
    assert item.walk_away_value == floor


@pytest.mark.parametrize(
    ("direction", "start", "target", "floor"),
    [
        ("MORE", 100, 200, 99.5),  # worse than start
        ("MORE", 100, 200, 200.5),  # past target
        ("LESS", 500, 400, 500.5),  # worse than start
        ("LESS", 500, 400, 399.5),  # past target
    ],
)
def test_floor_outside_start_and_target_is_rejected(direction, start, target, floor):
    body = item_body(
        direction=direction,
        start_value=start,
        target_value=target,
        walk_away_value=floor,
    )
    with pytest.raises(ValidationError, match="walk_away_value"):
        ItemCreate(**body)


def test_floor_is_required_and_checked_by_the_api(client: TestClient) -> None:
    missing = item_body()
    del missing["walk_away_value"]
    response = client.post("/scenarios", json=scenario_body(items=[missing]))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == [
        "body",
        "items",
        0,
        "walk_away_value",
    ]
    outside = item_body(walk_away_value=10)  # start 20,000, target 24,000
    response = client.post("/scenarios", json=scenario_body(items=[outside]))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "items", 0]


def test_the_floor_never_changes_the_hidden_limit() -> None:
    def limits_for(floors: list[float]) -> list[float]:
        items = [
            ItemCreate(**item_body(name=f"I{n}", walk_away_value=floor))
            for n, floor in enumerate(floors)
        ]
        rows = build_items(1, items, Difficulty.MEDIUM, random.Random(99))
        return [row.hidden_limit for row in rows]

    assert limits_for([20000, 20000]) == limits_for([24000, 21000])
    assert "walk_away_value" not in limits.generate_limit.__code__.co_varnames


def test_item_public_shows_the_floor(prep: dict) -> None:
    assert [i["walk_away_value"] for i in prep["items"]] == [120.0, 470.0]


# --- meeting time and counterpart details ---


def test_create_with_meeting_role_and_traits(client: TestClient) -> None:
    body = scenario_body(
        meeting_at="2026-12-03T10:00:00+02:00",
        counterpart_role="  Head of design  ",
        counterpart_traits=["  Patient ", "Data-driven"],
    )
    data = client.post("/scenarios", json=body).json()
    assert data["meeting_at"] == "2026-12-03T08:00:00Z"  # converted to UTC
    assert data["counterpart_role"] == "Head of design"
    assert data["counterpart_traits"] == ["Patient", "Data-driven"]
    assert client.get(f"/scenarios/{data['id']}").json() == data


def test_meeting_time_without_zone_is_utc(client: TestClient) -> None:
    body = scenario_body(meeting_at="2026-12-03T09:30:00")
    assert client.post("/scenarios", json=body).json()["meeting_at"] == (
        "2026-12-03T09:30:00Z"
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"meeting_at": "tomorrow"},
        {"counterpart_role": "x" * 81},
        {"counterpart_traits": ["a", "b", "c", "d", "e", "f"]},
        {"counterpart_traits": ["Calm", "  calm "]},
        {"counterpart_traits": ["x" * 31]},
        {"counterpart_traits": ["   "]},
        {"counterpart_traits": "Calm"},
    ],
)
def test_bad_meeting_role_or_traits_is_422(client: TestClient, overrides) -> None:
    response = client.post("/scenarios", json=scenario_body(**overrides))
    assert response.status_code == 422, overrides
    assert response.json()["detail"][0]["loc"][1] == next(iter(overrides))


def test_five_traits_and_an_80_character_role_are_accepted(client: TestClient):
    body = scenario_body(
        counterpart_role="r" * 80, counterpart_traits=["a", "b", "c", "d", "e"]
    )
    assert client.post("/scenarios", json=body).status_code == 201


# --- PATCH rules with and without tries ---

ALWAYS_EDITABLE = [
    {"title": "Renamed"},
    {"context": "New context"},
    {"meeting_at": "2026-12-10T09:00:00Z"},
    {"counterpart": "the new manager"},
    {"counterpart_role": "Director"},
    {"counterpart_traits": ["Busy"]},
]


@pytest.mark.parametrize("body", ALWAYS_EDITABLE)
def test_prep_fields_can_change_even_with_tries(
    client: TestClient, prep: dict, body: dict
) -> None:
    new_try(client, prep["id"], rounds=1)
    before = client.get(f"/scenarios/{prep['id']}").json()
    response = client.patch(f"/scenarios/{prep['id']}", json=body)
    assert response.status_code == 200, response.text
    data = response.json()
    field, value = next(iter(body.items()))
    assert data[field] == value
    # The items and their limits stay exactly as they were.
    assert data["items"] == before["items"]
    with Session(client.app.state.engine) as db:
        limits_now = db.exec(
            select(ScenarioItem.hidden_limit)
            .where(ScenarioItem.scenario_id == prep["id"])
            .order_by(col(ScenarioItem.position))
        ).all()
    assert limits_now == [130.0, 440.0]


@pytest.mark.parametrize(
    "body",
    [{"kind": "PURCHASE"}, {"difficulty": "HARD"}, {"items": [item_body()]}],
)
def test_locked_fields_change_without_tries(client: TestClient, prep, body) -> None:
    assert client.patch(f"/scenarios/{prep['id']}", json=body).status_code == 200


def test_meeting_at_null_clears_it_other_nulls_do_not(client: TestClient) -> None:
    scenario = client.post(
        "/scenarios", json=scenario_body(meeting_at="2026-12-03T09:00:00Z")
    ).json()
    path = f"/scenarios/{scenario['id']}"
    response = client.patch(path, json={"meeting_at": None})
    assert response.status_code == 200
    assert response.json()["meeting_at"] is None
    for field in ("counterpart_role", "counterpart_traits", "title"):
        assert client.patch(path, json={field: None}).status_code == 422


# --- arguments ---


def add_argument(client: TestClient, scenario_id: int, text: str, **extra):
    return client.post(
        f"/scenarios/{scenario_id}/arguments", json={"text": text, **extra}
    )


def test_create_argument(client: TestClient, prep: dict) -> None:
    response = add_argument(client, prep["id"], "  I have data.  ")
    assert response.status_code == 201
    data = response.json()
    assert set(data) == {
        "id",
        "scenario_id",
        "text",
        "priority",
        "position",
        "created_at",
    }
    assert data["scenario_id"] == prep["id"]
    assert data["text"] == "I have data."
    assert data["priority"] == "BACKUP"
    assert data["position"] == 1
    assert data["created_at"].endswith("Z")
    assert add_argument(client, prep["id"], "Second").json()["position"] == 2


def test_arguments_list_lead_first_then_by_position(client, prep) -> None:
    ids = {}
    for text, priority in [
        ("B1", "BACKUP"),
        ("L1", "LEAD"),
        ("B2", "BACKUP"),
        ("L2", "LEAD"),
    ]:
        ids[text] = add_argument(client, prep["id"], text, priority=priority).json()[
            "id"
        ]

    def order() -> list[str]:
        rows = client.get(f"/scenarios/{prep['id']}/arguments").json()
        return [row["text"] for row in rows]

    assert order() == ["L1", "L2", "B1", "B2"]
    client.patch(f"/arguments/{ids['B1']}", json={"priority": "LEAD"})
    assert order() == ["B1", "L1", "L2", "B2"]


def test_patch_argument(client: TestClient, prep: dict) -> None:
    argument = add_argument(client, prep["id"], "Old").json()
    path = f"/arguments/{argument['id']}"
    data = client.patch(path, json={"text": "  New  "}).json()
    assert (data["text"], data["priority"]) == ("New", "BACKUP")
    data = client.patch(path, json={"priority": "LEAD"}).json()
    assert (data["text"], data["priority"]) == ("New", "LEAD")
    assert data["position"] == argument["position"]
    assert client.patch(path, json={}).json() == data  # nothing to change


def test_delete_argument(client: TestClient, prep: dict) -> None:
    argument = add_argument(client, prep["id"], "Gone soon").json()
    response = client.delete(f"/arguments/{argument['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/scenarios/{prep['id']}/arguments").json() == []


def test_at_most_ten_arguments(client: TestClient, prep: dict) -> None:
    created = [add_argument(client, prep["id"], f"Point {n}").json() for n in range(10)]
    response = add_argument(client, prep["id"], "Eleven")
    assert response.status_code == 409
    assert response.json() == {"detail": "A negotiation can have at most 10 arguments"}
    assert len(client.get(f"/scenarios/{prep['id']}/arguments").json()) == 10
    client.delete(f"/arguments/{created[0]['id']}")
    assert add_argument(client, prep["id"], "Room again").status_code == 201


def test_arguments_change_even_with_tries(client: TestClient, prep: dict) -> None:
    new_try(client, prep["id"], rounds=1)
    argument = add_argument(client, prep["id"], "Still allowed")
    assert argument.status_code == 201
    path = f"/arguments/{argument.json()['id']}"
    assert client.patch(path, json={"priority": "LEAD"}).status_code == 200
    assert client.delete(path).status_code == 204


@pytest.mark.parametrize(
    ("method", "path", "detail"),
    [
        ("post", "/scenarios/9999/arguments", "Scenario 9999 not found"),
        ("get", "/scenarios/9999/arguments", "Scenario 9999 not found"),
        ("patch", "/arguments/9999", "Argument 9999 not found"),
        ("delete", "/arguments/9999", "Argument 9999 not found"),
    ],
)
def test_argument_404s(client: TestClient, method, path, detail) -> None:
    kwargs = {"json": {"text": "x"}} if method in ("post", "patch") else {}
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 404
    assert response.json() == {"detail": detail}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": ""},
        {"text": "   "},
        {"text": "x" * 301},
        {"text": "ok", "priority": "MAYBE"},
        {"text": "ok", "position": 3},
        {"text": None},
    ],
)
def test_create_argument_422(client: TestClient, prep: dict, body) -> None:
    response = client.post(f"/scenarios/{prep['id']}/arguments", json=body)
    assert response.status_code == 422, body
    assert client.get(f"/scenarios/{prep['id']}/arguments").json() == []


@pytest.mark.parametrize(
    "body",
    [{"text": None}, {"priority": None}, {"text": ""}, {"scenario_id": 1}],
)
def test_patch_argument_422(client: TestClient, prep: dict, body) -> None:
    argument = add_argument(client, prep["id"], "Keep me").json()
    response = client.patch(f"/arguments/{argument['id']}", json=body)
    assert response.status_code == 422, body
    rows = client.get(f"/scenarios/{prep['id']}/arguments").json()
    assert rows == [argument]


def test_300_character_argument_is_accepted(client: TestClient, prep: dict) -> None:
    assert add_argument(client, prep["id"], "x" * 300).status_code == 201


def test_deleting_a_scenario_deletes_its_arguments(client, prep) -> None:
    add_argument(client, prep["id"], "One")
    add_argument(client, prep["id"], "Two")
    assert client.delete(f"/scenarios/{prep['id']}").status_code == 204
    with Session(client.app.state.engine) as db:
        left = db.exec(select(Argument).where(Argument.scenario_id == prep["id"]))
        assert left.all() == []


# --- above_floor on offers and outcomes ---


def test_offers_say_whether_they_are_above_the_floor(client, prep) -> None:
    attempt_id = new_try(client, prep["id"], rounds=5)  # the MEDIUM cap
    rounds = client.get(f"/attempts/{attempt_id}").json()["rounds"]
    got = [[o["above_floor"] for o in r["counterpart_offer"]] for r in rounds]
    values = [[o["value"] for o in r["counterpart_offer"]] for r in rounds]
    assert values == [list(p) for p in zip(MORE_OFFERS, LESS_OFFERS, strict=True)][:5]
    assert got == [list(p) for p in zip(MORE_ABOVE, LESS_ABOVE, strict=True)][:5]


@pytest.mark.parametrize("rounds", [4, 5])
def test_outcome_rows_show_the_floor(client, prep, rounds) -> None:
    attempt_id = new_try(client, prep["id"], rounds=rounds)
    close(client, attempt_id, "DEAL")
    rows = client.get(f"/attempts/{attempt_id}/outcome").json()
    assert [r["walk_away_value"] for r in rows] == [120.0, 470.0]
    assert [r["agreed"] for r in rows] == [
        MORE_OFFERS[rounds - 1],
        LESS_OFFERS[rounds - 1],
    ]
    assert [r["above_floor"] for r in rows] == [
        MORE_ABOVE[rounds - 1],
        LESS_ABOVE[rounds - 1],
    ]


def test_no_deal_outcome_has_no_above_floor(client, prep) -> None:
    attempt_id = new_try(client, prep["id"], rounds=2)
    close(client, attempt_id, "NO_DEAL")
    rows = client.get(f"/attempts/{attempt_id}/outcome").json()
    assert [r["above_floor"] for r in rows] == [None, None]
    assert [r["walk_away_value"] for r in rows] == [120.0, 470.0]


def test_hidden_limit_still_only_in_the_outcome(client, prep) -> None:
    attempt_id = new_try(client, prep["id"], rounds=2)
    add_argument(client, prep["id"], "A point")
    for path in (
        f"/scenarios/{prep['id']}",
        f"/scenarios/{prep['id']}/arguments",
        f"/scenarios/{prep['id']}/summary",
        f"/attempts/{attempt_id}",
    ):
        assert "hidden_limit" not in client.get(path).text, path


# --- the summary ---


def summary(client: TestClient, scenario_id: int) -> dict:
    response = client.get(f"/scenarios/{scenario_id}/summary")
    assert response.status_code == 200
    return response.json()


def test_summary_with_no_tries(client: TestClient, prep: dict) -> None:
    item_ids = [i["id"] for i in prep["items"]]
    assert summary(client, prep["id"]) == {
        "tries": 0,
        "closed_tries": 0,
        "argument_count": 0,
        "best": [
            {"item_id": item_ids[0], "value": None, "above_floor": None},
            {"item_id": item_ids[1], "value": None, "above_floor": None},
        ],
        "steps": {
            "date_set": False,
            "arguments": False,
            "practised": False,
            "closed_above_floor": False,
        },
        "ready_steps": 0,
    }
    add_argument(client, prep["id"], "A point")
    data = summary(client, prep["id"])
    assert data["argument_count"] == 1
    assert data["steps"]["arguments"] is True
    assert data["ready_steps"] == 1


def test_summary_with_an_active_try(client: TestClient, prep: dict) -> None:
    attempt_id = new_try(client, prep["id"])
    data = summary(client, prep["id"])
    assert (data["tries"], data["closed_tries"]) == (1, 0)
    assert data["steps"]["practised"] is False  # a try without rounds
    client.post(f"/attempts/{attempt_id}/rounds", json={"user_message": "Hi"})
    data = summary(client, prep["id"])
    assert data["steps"]["practised"] is True
    assert data["steps"]["closed_above_floor"] is False
    assert [b["value"] for b in data["best"]] == [None, None]
    assert data["ready_steps"] == 1


def test_summary_with_a_deal_below_the_floor(client, prep) -> None:
    close(client, new_try(client, prep["id"], rounds=2), "DEAL")  # 110 and 480
    data = summary(client, prep["id"])
    assert (data["tries"], data["closed_tries"]) == (1, 1)
    assert [(b["value"], b["above_floor"]) for b in data["best"]] == [
        (110.0, False),
        (480.0, False),
    ]
    assert data["steps"]["closed_above_floor"] is False  # not every item
    assert data["ready_steps"] == 1


def test_summary_with_a_deal_above_the_floor(client, prep) -> None:
    close(client, new_try(client, prep["id"], rounds=3), "DEAL")  # 120 and 460
    close(client, new_try(client, prep["id"], rounds=4), "DEAL")  # 130 and 440
    add_argument(client, prep["id"], "A point")
    data = summary(client, prep["id"])
    assert [(b["value"], b["above_floor"]) for b in data["best"]] == [
        (130.0, True),  # MORE: the higher one
        (440.0, True),  # LESS: the lower one
    ]
    assert data["steps"] == {
        "date_set": False,
        "arguments": True,
        "practised": True,
        "closed_above_floor": True,
    }
    assert data["ready_steps"] == 3


def test_summary_best_takes_each_item_from_any_deal(client, prep) -> None:
    """Best values are per item, so they may come from different tries."""
    close(client, new_try(client, prep["id"], rounds=5), "DEAL")  # 130 and 440
    set_limits(client, prep["id"], [140.0, 480.0])  # what the next try offers
    # Round 5 offers the new limits: MORE 140 (better), LESS 480 (worse).
    close(client, new_try(client, prep["id"], rounds=5), "DEAL")
    data = summary(client, prep["id"])
    assert [b["value"] for b in data["best"]] == [140.0, 440.0]


def test_summary_with_no_deal(client: TestClient, prep: dict) -> None:
    close(client, new_try(client, prep["id"], rounds=5), "NO_DEAL")
    data = summary(client, prep["id"])
    assert (data["tries"], data["closed_tries"]) == (1, 1)
    assert [b["value"] for b in data["best"]] == [None, None]
    assert data["steps"]["practised"] is True
    assert data["steps"]["closed_above_floor"] is False


def test_summary_of_unknown_scenario_is_404(client: TestClient) -> None:
    response = client.get("/scenarios/9999/summary")
    assert response.status_code == 404
    assert response.json() == {"detail": "Scenario 9999 not found"}


# --- seeds ---


def test_seed_preparation_is_valid() -> None:
    for row in SEED_SCENARIOS:
        scenario = ScenarioCreate.model_validate(row)  # floors checked here
        assert all(item.walk_away_value is not None for item in scenario.items)
        arguments = SEED_ARGUMENTS[scenario.title]
        assert 2 <= len(arguments) <= 4
        for argument in arguments:
            ArgumentCreate.model_validate(argument)
    assert sum(row.get("meeting_at") is not None for row in SEED_SCENARIOS) == 1
    with_role = [row for row in SEED_SCENARIOS if row.get("counterpart_role")]
    assert len(with_role) == 1
    assert len(with_role[0]["counterpart_traits"]) == 2


def test_seed_arguments_are_added_once(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    try:
        SQLModel.metadata.create_all(engine)
        seed_scenarios(engine)
        with Session(engine) as db:
            first = len(db.exec(select(Argument)).all())
            one = db.exec(select(Argument)).first()
            db.delete(one)
            db.commit()
        assert first == sum(len(v) for v in SEED_ARGUMENTS.values())
        assert seed_scenarios(engine) == 0
        with Session(engine) as db:
            # Nothing duplicated, and the deleted argument does not come back.
            assert len(db.exec(select(Argument)).all()) == first - 1
    finally:
        engine.dispose()


def test_seeds_through_the_api(client: TestClient) -> None:
    seeds = {s["title"]: s for s in client.get("/scenarios").json()}
    salary = seeds["Annual salary review"]
    assert salary["meeting_at"] == "2026-12-03T09:00:00Z"
    assert [i["walk_away_value"] for i in salary["items"]] == [19000.0, 14.0, 2.0]
    car = seeds["Buying a used car"]
    assert car["counterpart_role"] == "Private seller"
    assert car["counterpart_traits"] == ["Patient", "Knows the market"]
    for seed in seeds.values():
        rows = client.get(f"/scenarios/{seed['id']}/arguments").json()
        assert 2 <= len(rows) <= 4
        assert rows[0]["priority"] == "LEAD"


# --- an older database gets the new columns ---


def test_upgrade_adds_the_new_columns_to_an_older_database(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)):
        pass  # creates the tables and the seeds
    engine = make_engine(url)
    try:
        with engine.begin() as conn:  # make it look like a database from before R0
            for table, column in [
                ("scenario_items", "walk_away_value"),
                ("scenarios", "meeting_at"),
                ("scenarios", "counterpart_role"),
                ("scenarios", "counterpart_traits"),
            ]:
                conn.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN {column}")
            conn.exec_driver_sql("DROP TABLE arguments")
        assert upgrade_schema(engine) == [
            "scenario_items.walk_away_value",
            "scenarios.meeting_at",
            "scenarios.counterpart_role",
            "scenarios.counterpart_traits",
        ]
        assert upgrade_schema(engine) == []  # a second run changes nothing
    finally:
        engine.dispose()

    with TestClient(create_app(url)) as client:
        scenarios = client.get("/scenarios").json()
        assert len(scenarios) == len(SEED_SCENARIOS)
        for scenario in scenarios:
            for item in scenario["items"]:
                assert item["walk_away_value"] == item["start_value"]
            assert scenario["meeting_at"] is None
            assert scenario["counterpart_role"] == ""
            assert scenario["counterpart_traits"] == []
        # The arguments table was created again, empty, and works.
        sid = scenarios[0]["id"]
        assert client.get(f"/scenarios/{sid}/arguments").json() == []
        assert add_argument(client, sid, "Works").status_code == 201


# --- the date_set step (it replaced "goal") ---


def test_steps_are_the_four_in_order(client: TestClient, prep: dict) -> None:
    assert list(summary(client, prep["id"])["steps"]) == [
        "date_set",
        "arguments",
        "practised",
        "closed_above_floor",
    ]


def test_date_set_follows_meeting_at(client: TestClient, prep: dict) -> None:
    url = f"/scenarios/{prep['id']}"
    assert summary(client, prep["id"])["steps"]["date_set"] is False
    client.patch(url, json={"meeting_at": "2026-12-03T09:00:00Z"})
    data = summary(client, prep["id"])
    assert data["steps"]["date_set"] is True
    assert data["ready_steps"] == 1
    client.patch(url, json={"meeting_at": None})
    data = summary(client, prep["id"])
    assert data["steps"]["date_set"] is False
    assert data["ready_steps"] == 0


def test_all_four_steps_ready(client: TestClient, prep: dict) -> None:
    client.patch(f"/scenarios/{prep['id']}", json={"meeting_at": "2026-12-03T09:00Z"})
    add_argument(client, prep["id"], "A point")
    close(client, new_try(client, prep["id"], rounds=5), "DEAL")  # 120 and 460
    data = summary(client, prep["id"])
    assert all(data["steps"].values())
    assert data["ready_steps"] == 4


# --- seed floors ---


def test_every_seed_floor_is_strictly_between_start_and_target() -> None:
    for row in SEED_SCENARIOS:
        for item in row["items"]:
            low, high = sorted((item["start_value"], item["target_value"]))
            assert low < item["walk_away_value"] < high, (row["title"], item["name"])


def test_upgrade_adds_the_label_columns_to_a_database_from_before_r4(
    tmp_path: Path,
) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)):
        pass
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE scenarios DROP COLUMN kind_label")
            conn.exec_driver_sql("ALTER TABLE scenario_items DROP COLUMN unit_label")
            conn.exec_driver_sql("DROP TABLE profile")
        assert upgrade_schema(engine) == [
            "scenarios.kind_label",
            "scenario_items.unit_label",
        ]
    finally:
        engine.dispose()
    with TestClient(create_app(url)) as client:
        scenarios = client.get("/scenarios").json()
        assert {s["kind_label"] for s in scenarios} == {""}
        assert {i["unit_label"] for s in scenarios for i in s["items"]} == {""}
        assert client.get("/profile").json()["display_name"] == "You"
