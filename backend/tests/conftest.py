import random
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.ai_client import get_ai_client
from app.main import create_app
from app.routers.scenarios import get_rng

TEST_SEED = 1234


class FakeAIClient:
    """The default AI service for tests: always answers, never a real model.

    /assess always rates STRONG: on EASY and MEDIUM that always moves them
    (MOVE_CHANCE 1.0), earning two ladder steps a round; on HARD it moves
    them when the hashed roll is under 0.8. /reply answers one line, adding
    the final line when the request says the offers are final. /feedback
    returns a valid review built from the request's round numbers, as model
    "test-model". A test that needs the AI service missing or failing pops
    the override first: `client.app.dependency_overrides.pop(get_ai_client)`
    (or `app.dependency_overrides.pop(get_ai_client)` on a bare `create_app`).
    """

    def reply(self, request: dict) -> str:
        offers = request.get("offers_text", "")
        message = (
            f"I hear you. Here is my offer: {offers}."
            if offers
            else "I hear you. Here is my offer."
        )
        if request.get("final"):
            return message + " This is as far as I can go."
        return message

    def assess(self, request: dict) -> tuple:
        from app.models import Assessment, Strength

        return Assessment.assessed, Strength.STRONG

    def feedback(self, request: dict) -> object:
        from app.ai_client import FeedbackResponse

        return FeedbackResponse(
            rounds=[
                {"number": rnd["number"], "tactic": "OTHER", "note": "Noted."}
                for rnd in request["rounds"]
            ],
            strengths=["Steady."],
            missed=[],
            next_try="Try again with a reason.",
            model="test-model",
        )


def install_fake_ai(app) -> None:
    """Put the default fake AI client on a bare `create_app` app (tests that
    build their app directly, without `make_client`)."""
    app.dependency_overrides[get_ai_client] = lambda: FakeAIClient()


def make_client(database_url: str = "sqlite://") -> TestClient:
    """An app whose hidden limits come from random.Random(TEST_SEED), with
    the default fake AI client installed."""
    app = create_app(database_url)
    rng = random.Random(TEST_SEED)
    app.dependency_overrides[get_rng] = lambda: rng
    install_fake_ai(app)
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
