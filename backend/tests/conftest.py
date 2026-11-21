import random
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.routers.scenarios import get_rng

TEST_SEED = 1234


def make_client(database_url: str = "sqlite://") -> TestClient:
    """An app whose hidden limits come from random.Random(TEST_SEED)."""
    app = create_app(database_url)
    rng = random.Random(TEST_SEED)
    app.dependency_overrides[get_rng] = lambda: rng
    return TestClient(app)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A fresh app on an in-memory SQLite database (seeded on startup)."""
    with make_client() as c:
        yield c


def item_body(**overrides) -> dict:
    body = {
        "name": "Salary",
        "unit": "CURRENCY",
        "direction": "MORE",
        "start_value": 20000,
        "target_value": 24000,
    }
    body |= overrides
    # The floor defaults to the item's own start value, which is always valid,
    # so tests about other fields don't have to think about it.
    body.setdefault("walk_away_value", body["start_value"])
    return body


def scenario_body(**overrides) -> dict:
    body = {
        "title": "Test scenario",
        "kind": "JOB_TERMS",
        "counterpart": "my manager",
        "context": "A test.",
        "difficulty": "MEDIUM",
        "items": [
            item_body(),
            item_body(
                name="Price",
                direction="LESS",
                start_value=500,
                target_value=400,
            ),
        ],
    }
    return body | overrides


@pytest.fixture
def scenario(client: TestClient) -> dict:
    response = client.post("/scenarios", json=scenario_body())
    assert response.status_code == 201
    return response.json()
