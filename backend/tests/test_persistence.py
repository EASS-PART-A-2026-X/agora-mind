"""Persistence needs a real file, so these tests use a temporary SQLite file."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.seed import SEED_DILEMMAS


def test_data_survives_restart(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"

    with TestClient(create_app(url)) as client:
        dilemma = client.post(
            "/dilemmas",
            json={"title": "Persisted", "prompt": "Still here?", "category": "test"},
        ).json()
        session = client.post(
            "/sessions", json={"dilemma_id": dilemma["id"], "thesis": "Yes."}
        ).json()
        client.patch(f"/sessions/{session['id']}", json={"state": "TURN_2"})

    # A brand-new app and engine on the same file simulates a process/container restart.
    with TestClient(create_app(url)) as client:
        assert client.get(f"/dilemmas/{dilemma['id']}").json() == dilemma
        restored = client.get(f"/sessions/{session['id']}").json()
        assert restored["thesis"] == "Yes."
        assert restored["state"] == "TURN_2"
        # Seeding on the second startup must not duplicate the seed dilemmas.
        assert len(client.get("/dilemmas").json()) == len(SEED_DILEMMAS) + 1


def test_database_url_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "nested" / "from_env.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")

    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200

    assert db_file.exists()
