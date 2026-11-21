"""Persistence needs a real file, so these tests use a temporary SQLite file."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel

from app.db import make_engine
from app.main import create_app
from app.models import Attempt, ScenarioCreate
from app.seed import SEED_SCENARIOS, seed_scenarios
from tests.conftest import scenario_body


def test_data_survives_restart(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"

    with TestClient(create_app(url)) as client:
        body = scenario_body(
            meeting_at="2026-12-03T09:00:00Z",
            counterpart_role="Head of sales",
            counterpart_traits=["Direct", "Busy"],
        )
        scenario = client.post("/scenarios", json=body).json()
        for text, priority in (("Lead point", "LEAD"), ("Backup point", "BACKUP")):
            response = client.post(
                f"/scenarios/{scenario['id']}/arguments",
                json={"text": text, "priority": priority},
            )
            assert response.status_code == 201
        arguments = client.get(f"/scenarios/{scenario['id']}/arguments").json()
        attempt_id = client.post(f"/scenarios/{scenario['id']}/attempts").json()["id"]
        for text in ("First offer", "Second offer"):
            response = client.post(
                f"/attempts/{attempt_id}/rounds", json={"user_message": text}
            )
            assert response.status_code == 201
        fork_response = client.post(
            f"/attempts/{attempt_id}/fork",
            json={"from_round": 2, "user_message": "A bolder second offer"},
        )
        assert fork_response.status_code == 201
        fork = fork_response.json()
        attempt = client.get(f"/attempts/{attempt_id}").json()
        assert attempt["rounds_used"] == 2

    # A brand-new app and engine on the same file simulates a process restart.
    with TestClient(create_app(url)) as client:
        assert client.get(f"/scenarios/{scenario['id']}").json() == scenario
        # The preparation survives too: floor, meeting, role, traits, arguments.
        assert scenario["meeting_at"] == "2026-12-03T09:00:00Z"
        assert scenario["counterpart_traits"] == ["Direct", "Busy"]
        assert [i["walk_away_value"] for i in scenario["items"]] == [20000.0, 500.0]
        assert client.get(f"/scenarios/{scenario['id']}/arguments").json() == arguments
        assert [a["text"] for a in arguments] == ["Lead point", "Backup point"]
        assert client.get(f"/attempts/{attempt_id}").json() == attempt
        assert client.get(f"/attempts/{fork['id']}").json() == fork
        assert [r["user_message"] for r in attempt["rounds"]] == [
            "First offer",
            "Second offer",
        ]
        assert [r["user_message"] for r in fork["rounds"]] == [
            "First offer",
            "A bolder second offer",
        ]
        # The counterpart's replies and offers survive the restart too.
        item_ids = [i["id"] for i in scenario["items"]]
        for r in attempt["rounds"] + fork["rounds"]:
            assert r["counterpart_message"]
            assert [o["item_id"] for o in r["counterpart_offer"]] == item_ids
        assert (
            fork["rounds"][0]["counterpart_offer"]
            == attempt["rounds"][0]["counterpart_offer"]
        )
        # A DEAL after the restart accepts the offers saved before it.
        assert (
            client.post(
                f"/attempts/{fork['id']}/close", json={"outcome": "DEAL"}
            ).status_code
            == 200
        )
        outcome = client.get(f"/attempts/{fork['id']}/outcome").json()
        assert [o["agreed"] for o in outcome] == [
            o["value"] for o in fork["rounds"][-1]["counterpart_offer"]
        ]
        # Seeding on the second startup must not duplicate the seed scenarios.
        titles = [s["title"] for s in client.get("/scenarios").json()]
        assert len(titles) == len(SEED_SCENARIOS) + 1
        assert len(set(titles)) == len(titles)


def test_seed_is_valid_and_idempotent(tmp_path: Path) -> None:
    for row in SEED_SCENARIOS:
        ScenarioCreate.model_validate(row)

    engine = make_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    try:
        SQLModel.metadata.create_all(engine)
        assert seed_scenarios(engine) == 3
        assert seed_scenarios(engine) == 0
    finally:
        engine.dispose()


def test_database_url_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "nested" / "from_env.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")

    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200
        assert len(client.get("/scenarios").json()) == len(SEED_SCENARIOS)

    assert db_file.exists()


def test_database_enforces_foreign_keys(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'fk.db'}")
    try:
        SQLModel.metadata.create_all(engine)
        with Session(engine) as db:
            db.add(Attempt(scenario_id=999))
            with pytest.raises(IntegrityError):
                db.commit()
    finally:
        engine.dispose()


# --- R6: examples on first start only, and is_example ---


def _titles_and_flags(client: TestClient) -> list[tuple[str, bool]]:
    return [(s["title"], s["is_example"]) for s in client.get("/scenarios").json()]


def test_first_start_adds_the_examples(tmp_path: Path) -> None:
    with TestClient(create_app(f"sqlite:///{tmp_path / 'app.db'}")) as client:
        # Newest first, so the last example added comes first.
        assert _titles_and_flags(client) == [
            (row["title"], True) for row in reversed(SEED_SCENARIOS)
        ]


def test_a_second_start_adds_nothing(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"
    with TestClient(create_app(url)) as client:
        first = client.get("/scenarios").json()
    with TestClient(create_app(url)) as client:
        assert client.get("/scenarios").json() == first


def test_a_deleted_example_does_not_come_back(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"
    with TestClient(create_app(url)) as client:
        examples = client.get("/scenarios").json()
        for example in examples:  # even deleting every example
            assert client.delete(f"/scenarios/{example['id']}").status_code == 204
    with TestClient(create_app(url)) as client:
        assert client.get("/scenarios").json() == []


def test_a_renamed_example_is_not_added_again(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"
    with TestClient(create_app(url)) as client:
        first = client.get("/scenarios").json()[0]
        client.patch(f"/scenarios/{first['id']}", json={"title": "My own review"})
    with TestClient(create_app(url)) as client:
        rows = _titles_and_flags(client)
        assert len(rows) == len(SEED_SCENARIOS)
        assert ("My own review", True) in rows  # still an example, just renamed


def test_an_existing_database_gets_no_examples(tmp_path: Path) -> None:
    """A database that already has scenarios (and no marker) is not a first
    start: it gets the marker, and no examples."""
    from sqlmodel import Session, select

    from app.models import AppMeta, Scenario

    engine = make_engine(f"sqlite:///{tmp_path / 'app.db'}")
    try:
        SQLModel.metadata.create_all(engine)
        with Session(engine) as db:
            db.add(Scenario(title="Mine", kind="PURCHASE", counterpart="x"))
            db.commit()
        assert seed_scenarios(engine) == 0
        with Session(engine) as db:
            assert [s.title for s in db.exec(select(Scenario)).all()] == ["Mine"]
            assert db.get(AppMeta, "examples_added") is not None
    finally:
        engine.dispose()


def test_user_scenarios_are_not_examples(client: TestClient) -> None:
    created = client.post("/scenarios", json=scenario_body())
    assert created.status_code == 201
    assert created.json()["is_example"] is False
    sid = created.json()["id"]
    assert client.get(f"/scenarios/{sid}").json()["is_example"] is False
    renamed = client.patch(f"/scenarios/{sid}", json={"title": "Annual salary review"})
    assert renamed.json()["is_example"] is False  # a seed's title is not enough


@pytest.mark.parametrize("method", ["post", "patch"])
def test_a_client_cannot_set_is_example(client: TestClient, method: str) -> None:
    if method == "post":
        response = client.post("/scenarios", json=scenario_body(is_example=True))
    else:
        sid = client.post("/scenarios", json=scenario_body()).json()["id"]
        response = client.patch(f"/scenarios/{sid}", json={"is_example": True})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "is_example"


def test_upgrade_marks_the_existing_seeds_as_examples(tmp_path: Path) -> None:
    """A database from before R6: seeds kept by title, plus a user record."""
    from app.db import ADDED_COLUMNS, upgrade_schema

    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)) as client:
        client.post("/scenarios", json=scenario_body(title="Mine"))
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE scenarios DROP COLUMN is_example")
        assert upgrade_schema(engine) == ["scenarios.is_example"]
    finally:
        engine.dispose()
    with TestClient(create_app(url)) as client:
        assert _titles_and_flags(client) == [  # newest first
            ("Mine", False),
            *((row["title"], True) for row in reversed(SEED_SCENARIOS)),
        ]
    # The upgrade's title list is the seed list.
    [fill] = [fill for _, column, _, fill in ADDED_COLUMNS if column == "is_example"]
    for row in SEED_SCENARIOS:
        assert f"'{row['title']}'" in fill
