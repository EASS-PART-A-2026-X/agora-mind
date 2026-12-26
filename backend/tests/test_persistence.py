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
from tests.conftest import install_fake_ai, scenario_body


def test_data_survives_restart(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"

    with TestClient(create_app(url)) as client:
        install_fake_ai(client.app)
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
        assert seed_scenarios(engine) == len(SEED_SCENARIOS)
        assert seed_scenarios(engine) == 0
    finally:
        engine.dispose()


def _older_database_with_originals_only(tmp_path: Path, titles: list[str]):
    """A database as if seeded before the seven newer examples existed:
    the original examples plus the old marker, but no v2 marker."""
    from app.models import AppMeta
    from app.seed import NEW_EXAMPLES_ADDED, _add_example, _row_randoms

    engine = make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    SQLModel.metadata.create_all(engine)
    row_randoms = _row_randoms()
    with Session(engine) as db:
        db.add(AppMeta(key="examples_added", value="2026-12-01T00:00:00Z"))
        assert db.get(AppMeta, NEW_EXAMPLES_ADDED) is None
        for row in SEED_SCENARIOS:
            if row["title"] in titles:
                _add_example(db, row, row_randoms[row["title"]])
    return engine


def test_backfill_adds_only_the_newer_examples(tmp_path: Path) -> None:
    from sqlmodel import select

    from app.models import Scenario
    from app.seed import ORIGINAL_SEED_TITLES

    engine = _older_database_with_originals_only(tmp_path, list(ORIGINAL_SEED_TITLES))
    try:
        assert seed_scenarios(engine) == 7
        assert seed_scenarios(engine) == 0  # the v2 marker: runs once
        with Session(engine) as db:
            titles = {s.title for s in db.exec(select(Scenario)).all()}
        assert titles == {row["title"] for row in SEED_SCENARIOS}
    finally:
        engine.dispose()


def test_backfill_never_restores_a_deleted_original(tmp_path: Path) -> None:
    from sqlmodel import select

    from app.models import Scenario
    from app.seed import ORIGINAL_SEED_TITLES

    kept = ["Annual salary review", "Website redesign quote"]  # car deleted
    engine = _older_database_with_originals_only(tmp_path, kept)
    try:
        assert seed_scenarios(engine) == 7
        with Session(engine) as db:
            titles = {s.title for s in db.exec(select(Scenario)).all()}
        assert "Buying a used car" not in titles
        assert titles == set(kept) | {
            row["title"]
            for row in SEED_SCENARIOS
            if row["title"] not in ORIGINAL_SEED_TITLES
        }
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


# --- Round 4: the "Warranty months" term is stripped from saved data ---


def _old_car_database(tmp_path: Path):
    """A database as if seeded before round 2: the used-car example with a
    "Warranty months" item, its offers, and round messages quoting it —
    the shape Roni's screenshots showed."""
    from app.models import (
        AppMeta,
        Attempt,
        AttemptFeedback,
        Round,
        RoundOffer,
        SavedLabel,
        Scenario,
        ScenarioItem,
        SetupDraft,
    )

    url = f"sqlite:///{tmp_path / 'old-car.db'}"
    engine = make_engine(url)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(AppMeta(key="examples_added", value="2026-12-01T00:00:00Z"))
        car = Scenario(
            title="Buying a used car",
            kind="PURCHASE",
            counterpart="the seller",
            difficulty="MEDIUM",
            is_example=True,
        )
        db.add(car)
        db.flush()
        price = ScenarioItem(
            scenario_id=car.id,
            position=1,
            name="Price",
            unit="CURRENCY",
            direction="LESS",
            start_value=62000,
            target_value=54000,
            walk_away_value=58000,
            hidden_limit=56000,
        )
        warranty = ScenarioItem(
            scenario_id=car.id,
            position=2,
            name="Warranty months",
            unit="COUNT",
            direction="MORE",
            start_value=0,
            target_value=6,
            walk_away_value=0,
            hidden_limit=6,
        )
        db.add(price)
        db.add(warranty)
        db.flush()
        attempt = Attempt(scenario_id=car.id)
        db.add(attempt)
        db.flush()
        round1 = Round(
            attempt_id=attempt.id,
            number=1,
            user_message="Could we agree on Price of 54,000, Warranty months of 6?",
            counterpart_message="My offer is Price 62,000, Warranty months 0.",
            reply_source="ai",
        )
        db.add(round1)
        db.flush()
        db.add(RoundOffer(round_id=round1.id, item_id=price.id, value=62000))
        db.add(RoundOffer(round_id=round1.id, item_id=warranty.id, value=0))
        db.add(
            AttemptFeedback(
                attempt_id=attempt.id,
                review={
                    "rounds": [
                        {
                            "number": 1,
                            "tactic": "ANCHOR",
                            "note": "You asked for a warranty of 6 months.",
                        }
                    ],
                    "strengths": ["You named a number."],
                    "missed": [],
                    "next_try": "Try again.",
                },
                model="stub",
            )
        )
        db.add(
            SetupDraft(
                state={
                    "answers": {
                        "title": "Buying a used car",
                        "items": [
                            {"name": "Price"},
                            {"name": "Warranty months"},
                        ],
                    },
                    "step": "items",
                }
            )
        )
        db.add(SavedLabel(kind="unit", text="Warranty months"))
        db.commit()
        scenario_id = car.id
    return url, engine, scenario_id


def _warranty_hits(engine) -> list[str]:
    """Every stored text that still mentions the term, as table.column."""
    from sqlalchemy import text

    hits = []
    with engine.connect() as conn:
        for table, column in [
            ("scenario_items", "name"),
            ("rounds", "user_message"),
            ("rounds", "counterpart_message"),
            ("setup_drafts", "state"),
            ("saved_labels", "text"),
            ("attempt_feedback", "review"),
            ("scenarios", "title"),
            ("scenarios", "context"),
        ]:
            count = conn.execute(
                text(
                    f"SELECT COUNT(*) FROM {table}"
                    f" WHERE lower({column}) LIKE '%warranty%'"
                )
            ).scalar()
            if count:
                hits.append(f"{table}.{column} ({count})")
    return hits


def test_migration_strips_warranty_from_an_old_database(tmp_path: Path) -> None:
    from sqlmodel import select

    from app.db import migrate_removed_terms
    from app.models import Round, Scenario, ScenarioItem

    url, engine, scenario_id = _old_car_database(tmp_path)
    try:
        counts = migrate_removed_terms(engine)
        assert counts["items"] == 1
        assert counts["round_offers"] == 1
        assert counts["rounds"] == 1
        assert counts["drafts"] == 1
        assert counts["labels"] == 1
        assert counts["feedback"] == 1  # the review still named the term
        assert _warranty_hits(engine) == []
        # The scrubbed messages still read as sentences, with the price kept.
        with Session(engine) as db:
            round1 = db.exec(select(Round)).one()
            assert round1.user_message == "Could we agree on Price of 54,000?"
            assert round1.counterpart_message == "My offer is Price 62,000."
            scenario = db.get(Scenario, scenario_id)
            assert [
                item.name
                for item in db.exec(
                    select(ScenarioItem).where(ScenarioItem.scenario_id == scenario.id)
                ).all()
            ] == ["Price"]
        # A second run changes nothing.
        assert migrate_removed_terms(engine) == {k: 0 for k in counts}
        assert _warranty_hits(engine) == []
    finally:
        engine.dispose()


def test_startup_migrates_an_old_database(tmp_path: Path) -> None:
    """The lifespan runs the migration, so a restart is enough: the car
    example comes back Price-only, and the word appears nowhere."""
    url, engine, scenario_id = _old_car_database(tmp_path)
    engine.dispose()
    with TestClient(create_app(url)) as client:
        scenario = client.get(f"/scenarios/{scenario_id}").json()
        assert [item["name"] for item in scenario["items"]] == ["Price"]
        assert "Warranty" not in client.get(f"/attempts?scenario_id={scenario_id}").text
    engine = make_engine(url)
    try:
        assert _warranty_hits(engine) == []
    finally:
        engine.dispose()
