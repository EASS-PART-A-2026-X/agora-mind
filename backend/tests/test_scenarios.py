import json
import random
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, col, select

from app import main
from app.db import make_engine
from app.limits import generate_limit
from app.main import create_app
from app.models import (
    Attempt,
    Difficulty,
    Direction,
    Scenario,
    ScenarioItem,
    ScenarioKind,
    Unit,
)
from app.seed import SEED_SCENARIOS, seed_scenarios
from tests.conftest import TEST_SEED, item_body, scenario_body

# --- helpers ---


def keys_anywhere(data: Any) -> set[str]:
    """Every dict key at any depth of a JSON value."""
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


def assert_no_limit(response) -> None:
    assert "hidden_limit" not in keys_anywhere(response.json())
    assert "hidden_limit" not in response.text


def db_items(client: TestClient, scenario_id: int) -> list[ScenarioItem]:
    with Session(client.app.state.engine) as db:
        return list(
            db.exec(
                select(ScenarioItem)
                .where(ScenarioItem.scenario_id == scenario_id)
                .order_by(col(ScenarioItem.position))
            ).all()
        )


def add_attempt(client: TestClient, scenario_id: int) -> None:
    """No attempt routes yet (Task 3), so write the row directly."""
    with Session(client.app.state.engine) as db:
        db.add(Attempt(scenario_id=scenario_id))
        db.commit()


def post_raw(client: TestClient, text: str):
    return client.post(
        "/scenarios", content=text, headers={"Content-Type": "application/json"}
    )


# --- health and seed ---


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "ai_service": {
            "available": False,
            "model": None,
            "reason": "not_configured",
        },
    }


def test_health_reports_the_ai_service_as_unreachable_when_configured(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setenv("AI_SERVICE_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(main, "_ai_status_at", 0.0)
    assert client.get("/health").json()["ai_service"] == {
        "available": False,
        "model": None,
        "reason": "unreachable",
    }


def test_health_reports_the_ai_service_as_available(client, monkeypatch) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {
                        "status": "ok",
                        "model": "ollama:ai/gemma3-qat:4B",
                        "model_configured": True,
                    }
                ).encode()
            )

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv(
            "AI_SERVICE_URL", f"http://127.0.0.1:{server.server_address[1]}"
        )
        monkeypatch.setattr(main, "_ai_status_at", 0.0)
        assert client.get("/health").json()["ai_service"] == {
            "available": True,
            "model": "ollama:ai/gemma3-qat:4B",
            "reason": "ok",
        }
    finally:
        server.shutdown()
        server.server_close()


def test_seed_covers_every_kind(client: TestClient) -> None:
    body = client.get("/scenarios").json()
    # Newest first: the examples were added in SEED_SCENARIOS order.
    titles = [row["title"] for row in reversed(SEED_SCENARIOS)]
    assert [s["title"] for s in body] == titles
    # OTHER has no seed: it needs a label of the user's own.
    assert sorted({s["kind"] for s in body}) == sorted(set(ScenarioKind) - {"OTHER"})


def _limits(engine) -> dict[tuple[str, int], float]:
    with Session(engine) as db:
        rows = db.exec(
            select(
                Scenario.title, ScenarioItem.position, ScenarioItem.hidden_limit
            ).join(ScenarioItem, ScenarioItem.scenario_id == Scenario.id)
        ).all()
    return {(title, pos): limit for title, pos, limit in rows}


def test_seed_is_idempotent_and_reproducible(tmp_path: Path) -> None:
    first = make_engine(f"sqlite:///{tmp_path / 'a.db'}")
    second = make_engine(f"sqlite:///{tmp_path / 'b.db'}")
    for engine in (first, second):
        SQLModel.metadata.create_all(engine)
        assert seed_scenarios(engine) == len(SEED_SCENARIOS)
        assert seed_scenarios(engine) == 0
    assert _limits(first) == _limits(second)
    assert len(_limits(first)) == sum(len(r["items"]) for r in SEED_SCENARIOS)
    first.dispose()
    second.dispose()


def test_deleted_example_stays_deleted_and_the_rest_keep_their_limits(
    tmp_path: Path,
) -> None:
    """R6: examples go in only on first start. A deleted one does not come back
    (it used to, by title), and the others keep their hidden limits."""
    url = f"sqlite:///{tmp_path / 'app.db'}"
    with TestClient(create_app(url)) as client:
        before = _limits(client.app.state.engine)
        middle = client.get("/scenarios").json()[1]
        assert client.delete(f"/scenarios/{middle['id']}").status_code == 204
    with TestClient(create_app(url)) as client:
        titles = [s["title"] for s in client.get("/scenarios").json()]
        assert middle["title"] not in titles
        assert len(titles) == len(SEED_SCENARIOS) - 1
        after = _limits(client.app.state.engine)
        assert after == {k: v for k, v in before.items() if k[0] != middle["title"]}


# --- hidden_limit never leaves the API ---


def test_hidden_limit_never_appears_in_any_response(client: TestClient) -> None:
    created = client.post("/scenarios", json=scenario_body())
    assert created.status_code == 201
    scenario_id = created.json()["id"]
    responses = [
        created,
        client.get("/scenarios"),
        client.get("/scenarios", params={"offset": 1, "limit": 2}),
        client.get(f"/scenarios/{scenario_id}"),
        client.patch(f"/scenarios/{scenario_id}", json={"title": "Renamed"}),
        client.patch(f"/scenarios/{scenario_id}", json={"difficulty": "HARD"}),
        client.patch(
            f"/scenarios/{scenario_id}", json={"items": [item_body(name="Bonus")]}
        ),
    ]
    for response in responses:
        assert response.status_code in (200, 201)
        assert_no_limit(response)
    # The limits do exist; they just stay in the database.
    assert all(item.hidden_limit is not None for item in db_items(client, scenario_id))


def test_openapi_shows_hidden_limit_only_in_the_outcome(client: TestClient) -> None:
    """Only OutcomePublic carries the limit, and only /outcome returns it."""
    spec = client.get("/openapi.json").json()
    schemas = {
        name
        for name, schema in spec["components"]["schemas"].items()
        if "hidden_limit" in json.dumps(schema)
    }
    assert schemas == {"OutcomePublic"}
    paths = {
        path
        for path, operations in spec["paths"].items()
        if "OutcomePublic" in json.dumps(operations)
    }
    assert paths == {"/attempts/{attempt_id}/outcome"}


# --- create ---


def test_create_returns_scenario_with_ordered_items(client: TestClient) -> None:
    body = scenario_body(title="  Padded  ")
    response = client.post("/scenarios", json=body)
    assert response.status_code == 201
    data = response.json()
    assert data["id"] > 0
    assert data["title"] == "Padded"
    assert data["created_at"].endswith("Z")
    assert [i["position"] for i in data["items"]] == [1, 2]
    assert [i["name"] for i in data["items"]] == ["Salary", "Price"]
    assert set(data["items"][0]) == {
        "id",
        "position",
        "name",
        "unit",
        "unit_label",
        "direction",
        "start_value",
        "target_value",
        "walk_away_value",
    }
    assert data["meeting_at"] is None
    assert data["counterpart_role"] == ""
    assert data["counterpart_traits"] == []


def test_create_defaults(client: TestClient) -> None:
    body = scenario_body()
    del body["context"], body["difficulty"]
    data = client.post("/scenarios", json=body).json()
    assert data["context"] == ""
    assert data["difficulty"] == "MEDIUM"


def test_create_limits_come_from_the_injected_rng(client: TestClient) -> None:
    body = scenario_body(difficulty="HARD")
    scenario_id = client.post("/scenarios", json=body).json()["id"]
    rng = random.Random(TEST_SEED)
    expected = [
        generate_limit(
            i["start_value"],
            i["target_value"],
            Direction(i["direction"]),
            Difficulty.HARD,
            Unit(i["unit"]),
            rng,
        )
        for i in body["items"]
    ]
    assert [item.hidden_limit for item in db_items(client, scenario_id)] == expected


# --- 422 on invalid input ---

SEVEN = [item_body(name=f"Item {n}") for n in range(7)]


@pytest.mark.parametrize(
    "body",
    [
        scenario_body(items=[item_body(start_value=100, target_value=100)]),
        scenario_body(items=[item_body(start_value=100, target_value=90)]),
        scenario_body(
            items=[item_body(direction="LESS", start_value=100, target_value=100)]
        ),
        scenario_body(
            items=[item_body(direction="LESS", start_value=100, target_value=110)]
        ),
        scenario_body(items=[]),
        scenario_body(items=SEVEN),
        scenario_body(items=[item_body(), item_body(name="  salary ")]),
        scenario_body(surprise=1),
        scenario_body(items=[item_body(hidden_limit=1)]),
        scenario_body(items=[item_body(start_value=-1)]),
        scenario_body(items=[item_body(target_value=-5, direction="LESS")]),
        scenario_body(title="   "),
        scenario_body(kind="RENT"),
    ],
    ids=[
        "MORE-target-equals-start",
        "MORE-target-below-start",
        "LESS-target-equals-start",
        "LESS-target-above-start",
        "0-items",
        "7-items",
        "duplicate-names",
        "unknown-field",
        "unknown-item-field",
        "negative-start",
        "negative-target",
        "blank-title",
        "unknown-kind",
    ],
)
def test_create_rejects_invalid(client: TestClient, body: dict) -> None:
    response = client.post("/scenarios", json=body)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_create_rejects_nan_and_infinity(client: TestClient, token: str) -> None:
    text = json.dumps(scenario_body()).replace("24000", token, 1)
    assert token in text
    response = post_raw(client, text)
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert set(error) == {"loc", "msg", "type"}
    assert error["loc"][-1] == "target_value"


def test_rejected_create_writes_nothing(client: TestClient) -> None:
    before = len(client.get("/scenarios").json())
    client.post("/scenarios", json=scenario_body(items=[]))
    assert len(client.get("/scenarios").json()) == before


# --- list and pagination ---


def test_list_is_newest_first_and_paginates(client: TestClient) -> None:
    for n in range(4):
        client.post("/scenarios", json=scenario_body(title=f"Mine {n}"))
    everything = client.get("/scenarios").json()
    ids = [s["id"] for s in everything]
    assert ids == sorted(ids, reverse=True)
    assert everything[0]["title"] == "Mine 3"  # the newest
    assert len(everything) == len(SEED_SCENARIOS) + 4

    page = client.get("/scenarios", params={"offset": 2, "limit": 3}).json()
    assert [s["id"] for s in page] == ids[2:5]
    assert all(len(s["items"]) >= 1 for s in page)
    assert client.get("/scenarios", params={"offset": 1000}).json() == []


def test_list_limit_bounds(client: TestClient) -> None:
    for n in range(3):
        client.post("/scenarios", json=scenario_body(title=f"Mine {n}"))
    assert len(client.get("/scenarios", params={"limit": 1}).json()) == 1
    assert client.get("/scenarios", params={"limit": 100}).status_code == 200


def test_list_default_limit_is_50(client: TestClient) -> None:
    for n in range(50):
        client.post("/scenarios", json=scenario_body(title=f"Mine {n}"))
    assert len(client.get("/scenarios").json()) == 50


@pytest.mark.parametrize(
    "params",
    [
        {"offset": -1},
        {"limit": 0},
        {"limit": 101},
        {"limit": -1},
        {"offset": "x"},
        {"limit": "ten"},
    ],
)
def test_list_rejects_bad_pagination(client: TestClient, params: dict) -> None:
    response = client.get("/scenarios", params=params)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][0] == "query"


# --- read one ---


def test_get_one(client: TestClient, scenario: dict) -> None:
    response = client.get(f"/scenarios/{scenario['id']}")
    assert response.status_code == 200
    assert response.json() == scenario


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_unknown_id_is_404(client: TestClient, method: str) -> None:
    kwargs = {"json": {"title": "x"}} if method == "patch" else {}
    response = getattr(client, method)("/scenarios/9999", **kwargs)
    assert response.status_code == 404
    assert response.json()["detail"] == "Scenario 9999 not found"


def test_non_integer_id_is_422(client: TestClient) -> None:
    response = client.get("/scenarios/abc")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "scenario_id"]


# --- update ---


def test_patch_changes_only_sent_fields(client: TestClient, scenario: dict) -> None:
    before = [i.hidden_limit for i in db_items(client, scenario["id"])]
    response = client.patch(
        f"/scenarios/{scenario['id']}", json={"title": "  New title  "}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "New title"
    assert {k: v for k, v in data.items() if k != "title"} == {
        k: v for k, v in scenario.items() if k != "title"
    }
    assert [i.hidden_limit for i in db_items(client, scenario["id"])] == before


def test_patch_items_replaces_list_and_redraws_limits(
    client: TestClient, scenario: dict
) -> None:
    new_items = [
        item_body(name="Days off", unit="DAYS", start_value=10, target_value=20),
        item_body(name="Bonus", start_value=0, target_value=5000),
        item_body(
            name="Notice",
            unit="DAYS",
            direction="LESS",
            start_value=60,
            target_value=30,
        ),
    ]
    response = client.patch(f"/scenarios/{scenario['id']}", json={"items": new_items})
    assert response.status_code == 200
    items = response.json()["items"]
    assert [i["name"] for i in items] == ["Days off", "Bonus", "Notice"]
    assert [i["position"] for i in items] == [1, 2, 3]
    old_ids = {i["id"] for i in scenario["items"]}
    assert old_ids.isdisjoint(i["id"] for i in items)

    rows = db_items(client, scenario["id"])
    assert [r.name for r in rows] == ["Days off", "Bonus", "Notice"]
    for row in rows:
        assert row.hidden_limit != row.start_value
        assert (row.hidden_limit > row.start_value) == (row.direction == "MORE")


def test_patch_difficulty_redraws_limits(client: TestClient, scenario: dict) -> None:
    before = db_items(client, scenario["id"])
    response = client.patch(f"/scenarios/{scenario['id']}", json={"difficulty": "EASY"})
    assert response.status_code == 200
    assert [i["name"] for i in response.json()["items"]] == [r.name for r in before]
    after = db_items(client, scenario["id"])
    assert [r.hidden_limit for r in after] != [r.hidden_limit for r in before]
    for row in after:  # EASY: at least 90% of the way to target, minus rounding
        low = row.start_value + 0.9 * (row.target_value - row.start_value)
        assert abs(row.hidden_limit - row.start_value) >= abs(low - row.start_value) - 5


@pytest.mark.parametrize(
    "body",
    [
        {"title": None},
        {"items": None},
        {"difficulty": None},
        {"surprise": 1},
        {"id": 5},
        {"items": []},
        {"items": SEVEN},
        {"items": [item_body(), item_body(name="SALARY")]},
        {"items": [item_body(start_value=10, target_value=5)]},
        {"items": [item_body(direction="LESS", start_value=5, target_value=10)]},
        {"items": [item_body(start_value=-1)]},
    ],
)
def test_patch_rejects_invalid(client: TestClient, scenario: dict, body) -> None:
    response = client.patch(f"/scenarios/{scenario['id']}", json=body)
    assert response.status_code == 422
    assert client.get(f"/scenarios/{scenario['id']}").json() == scenario


@pytest.mark.parametrize("token", ["NaN", "Infinity", "1e999"])
def test_patch_rejects_nan_and_infinity(
    client: TestClient, scenario: dict, token: str
) -> None:
    text = json.dumps({"items": [item_body()]}).replace("24000", token, 1)
    response = client.patch(
        f"/scenarios/{scenario['id']}",
        content=text,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "PURCHASE"},
        {"difficulty": "HARD"},
        {"items": [item_body()]},
        {"title": "Edit", "difficulty": "HARD"},  # one locked field is enough
    ],
)
def test_patch_with_attempts_is_409(client: TestClient, scenario: dict, body) -> None:
    add_attempt(client, scenario["id"])
    before = [i.hidden_limit for i in db_items(client, scenario["id"])]
    response = client.patch(f"/scenarios/{scenario['id']}", json=body)
    assert response.status_code == 409
    assert "has attempts" in response.json()["detail"]
    assert client.get(f"/scenarios/{scenario['id']}").json() == scenario
    assert [i.hidden_limit for i in db_items(client, scenario["id"])] == before


def test_patch_invalid_body_is_422_even_with_attempts(
    client: TestClient, scenario: dict
) -> None:
    add_attempt(client, scenario["id"])
    response = client.patch(f"/scenarios/{scenario['id']}", json={"title": None})
    assert response.status_code == 422


# --- delete ---


def test_delete_removes_scenario_and_items(client: TestClient, scenario: dict) -> None:
    response = client.delete(f"/scenarios/{scenario['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/scenarios/{scenario['id']}").status_code == 404
    assert db_items(client, scenario["id"]) == []
    assert client.delete(f"/scenarios/{scenario['id']}").status_code == 404


def test_delete_with_attempts_is_409(client: TestClient, scenario: dict) -> None:
    add_attempt(client, scenario["id"])
    response = client.delete(f"/scenarios/{scenario['id']}")
    assert response.status_code == 409
    assert "has attempts" in response.json()["detail"]
    assert client.get(f"/scenarios/{scenario['id']}").json() == scenario
    assert len(db_items(client, scenario["id"])) == len(scenario["items"])


def test_delete_with_attempts_and_feedback_removes_the_feedback(
    client: TestClient, scenario: dict
) -> None:
    """A closed attempt with coach feedback: deleting the scenario with
    include_attempts=true removes the feedback rows too (they point at the
    attempt with an enforced foreign key, so leaving them behind is a 500)."""
    import httpx

    from app.ai_client import AIClient, get_ai_client
    from app.models import AttemptFeedback
    from tests.test_attempts import add_rounds, close, new_attempt

    attempt = new_attempt(client, scenario["id"])
    add_rounds(client, attempt["id"], 1)
    assert close(client, attempt["id"], {"outcome": "DEAL"}).status_code == 200

    review = {
        "rounds": [{"number": 1, "tactic": "QUESTION", "note": "You asked first."}],
        "strengths": ["You asked questions."],
        "missed": [],
        "next_try": "Hold your position a little longer.",
        "model": "test-model",
    }
    client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
        "http://ai-service",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=review)),
    )
    try:
        assert client.post(f"/attempts/{attempt['id']}/feedback").status_code == 201
    finally:
        client.app.dependency_overrides.pop(get_ai_client, None)

    response = client.delete(f"/scenarios/{scenario['id']}?include_attempts=true")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/scenarios/{scenario['id']}").status_code == 404
    with Session(client.app.state.engine) as db:
        assert (
            db.exec(
                select(AttemptFeedback).where(
                    AttemptFeedback.attempt_id == attempt["id"]
                )
            ).all()
            == []
        )


# --- PERCENT values are at most 100 ---


@pytest.mark.parametrize(("value", "status"), [(100, 201), (100.5, 422)])
def test_percent_target_cap(client: TestClient, value: float, status: int) -> None:
    body = scenario_body(
        items=[
            item_body(name="Deposit", unit="PERCENT", start_value=0, target_value=value)
        ]
    )
    response = client.post("/scenarios", json=body)
    assert response.status_code == status
    if status == 422:
        assert "100%" in response.json()["detail"][0]["msg"]
