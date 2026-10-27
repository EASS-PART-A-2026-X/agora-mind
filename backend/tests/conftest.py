from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A fresh app on an in-memory SQLite database (seeded on startup)."""
    with TestClient(create_app("sqlite://")) as c:
        yield c


@pytest.fixture
def dilemma(client: TestClient) -> dict:
    response = client.post(
        "/dilemmas",
        json={
            "title": "Test dilemma",
            "prompt": "Is this a test?",
            "category": "testing",
        },
    )
    assert response.status_code == 201
    return response.json()
