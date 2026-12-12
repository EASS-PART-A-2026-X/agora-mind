import pytest
from fastapi.testclient import TestClient
from pydantic_ai import models

from app.main import app, daily_cap

# Safety net: a real model request anywhere in the tests raises instead of
# costing money. FunctionModel and TestModel are never real requests.
models.ALLOW_MODEL_REQUESTS = False


@pytest.fixture(autouse=True)
def fresh_cap(monkeypatch):
    monkeypatch.delenv("AI_DAILY_REQUEST_LIMIT", raising=False)
    daily_cap.reset()
    yield
    daily_cap.reset()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
