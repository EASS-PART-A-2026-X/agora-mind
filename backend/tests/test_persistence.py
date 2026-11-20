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
        scenario = client.post("/scenarios", json=scenario_body()).json()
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
