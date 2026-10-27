from datetime import datetime

import pytest
from fastapi.testclient import TestClient


def create_session(
    client: TestClient, dilemma_id: int, thesis: str = "Lying is always wrong."
):
    return client.post("/sessions", json={"dilemma_id": dilemma_id, "thesis": thesis})


def test_create_session_starts_at_turn_1(client: TestClient, dilemma: dict) -> None:
    response = create_session(client, dilemma["id"])
    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["dilemma_id"] == dilemma["id"]
    assert body["thesis"] == "Lying is always wrong."
    assert body["state"] == "TURN_1"
    datetime.fromisoformat(body["created_at"])


def test_read_and_list_sessions(client: TestClient, dilemma: dict) -> None:
    created = create_session(client, dilemma["id"]).json()
    assert client.get(f"/sessions/{created['id']}").json() == created
    listed = client.get("/sessions")
    assert listed.status_code == 200
    assert listed.json() == [created]


def test_create_session_for_missing_dilemma_returns_422(client: TestClient) -> None:
    response = create_session(client, 9999)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "dilemma_id"]


@pytest.mark.parametrize(
    "payload",
    [
        {"thesis": "No dilemma"},
        {"dilemma_id": 1, "thesis": ""},
        {"dilemma_id": 1, "thesis": "   "},
        {"dilemma_id": 0, "thesis": "Zero id"},
        {"dilemma_id": "one", "thesis": "Bad id"},
        {"dilemma_id": 1, "thesis": "Sets state", "state": "COMPLETED"},
    ],
    ids=[
        "missing-dilemma-id",
        "empty-thesis",
        "blank-thesis",
        "zero-id",
        "non-int-id",
        "client-set-state",
    ],
)
def test_create_invalid_session_returns_422(client: TestClient, payload: dict) -> None:
    assert client.post("/sessions", json=payload).status_code == 422


def test_update_session(client: TestClient, dilemma: dict) -> None:
    created = create_session(client, dilemma["id"]).json()
    response = client.patch(
        f"/sessions/{created['id']}", json={"state": "TURN_2", "thesis": "Revised."}
    )
    assert response.status_code == 200
    assert response.json() == {**created, "state": "TURN_2", "thesis": "Revised."}


@pytest.mark.parametrize(
    "payload",
    [
        {"state": "TURN_4"},
        {"state": None},
        {"thesis": ""},
        {"dilemma_id": 2},
        {"created_at": "2020-01-01T00:00:00"},
    ],
    ids=[
        "unknown-state",
        "null-state",
        "empty-thesis",
        "change-dilemma",
        "change-created-at",
    ],
)
def test_update_invalid_session_returns_422(
    client: TestClient, dilemma: dict, payload: dict
) -> None:
    created = create_session(client, dilemma["id"]).json()
    assert client.patch(f"/sessions/{created['id']}", json=payload).status_code == 422


def advance(client: TestClient, session_id: int, state: str):
    return client.patch(f"/sessions/{session_id}", json={"state": state})


def test_state_moves_forward_one_step_at_a_time(
    client: TestClient, dilemma: dict
) -> None:
    session_id = create_session(client, dilemma["id"]).json()["id"]
    for state in ["TURN_2", "TURN_3", "COMPLETED"]:
        response = advance(client, session_id, state)
        assert response.status_code == 200
        assert response.json()["state"] == state


@pytest.mark.parametrize(
    "path, target",
    [
        ([], "TURN_3"),
        ([], "COMPLETED"),
        (["TURN_2"], "COMPLETED"),
    ],
    ids=["turn1-to-turn3", "turn1-to-completed", "turn2-to-completed"],
)
def test_skipping_a_step_returns_409(
    client: TestClient, dilemma: dict, path: list, target: str
) -> None:
    session_id = create_session(client, dilemma["id"]).json()["id"]
    for state in path:
        assert advance(client, session_id, state).status_code == 200
    before = client.get(f"/sessions/{session_id}").json()

    assert advance(client, session_id, target).status_code == 409
    assert client.get(f"/sessions/{session_id}").json() == before


@pytest.mark.parametrize(
    "path, target",
    [
        (["TURN_2"], "TURN_1"),
        (["TURN_2", "TURN_3"], "TURN_2"),
        (["TURN_2", "TURN_3"], "TURN_1"),
        ([], "TURN_1"),
    ],
    ids=["turn2-to-turn1", "turn3-to-turn2", "turn3-to-turn1", "turn1-to-turn1"],
)
def test_going_backwards_or_staying_returns_409(
    client: TestClient, dilemma: dict, path: list, target: str
) -> None:
    session_id = create_session(client, dilemma["id"]).json()["id"]
    for state in path:
        assert advance(client, session_id, state).status_code == 200
    before = client.get(f"/sessions/{session_id}").json()

    assert advance(client, session_id, target).status_code == 409
    assert client.get(f"/sessions/{session_id}").json() == before


@pytest.mark.parametrize(
    "payload",
    [
        {"state": "COMPLETED"},
        {"state": "TURN_1"},
        {"state": "TURN_3"},
        {"thesis": "Changed my mind."},
        {},
    ],
    ids=["same-state", "back-to-turn1", "back-to-turn3", "edit-thesis", "empty-body"],
)
def test_completed_session_cannot_change(
    client: TestClient, dilemma: dict, payload: dict
) -> None:
    session_id = create_session(client, dilemma["id"]).json()["id"]
    for state in ["TURN_2", "TURN_3", "COMPLETED"]:
        assert advance(client, session_id, state).status_code == 200
    before = client.get(f"/sessions/{session_id}").json()

    assert client.patch(f"/sessions/{session_id}", json=payload).status_code == 409
    assert client.get(f"/sessions/{session_id}").json() == before


def test_delete_session(client: TestClient, dilemma: dict) -> None:
    created = create_session(client, dilemma["id"]).json()
    response = client.delete(f"/sessions/{created['id']}")
    assert response.status_code == 204
    assert client.get(f"/sessions/{created['id']}").status_code == 404
    # The dilemma can be deleted once it has no sessions left.
    assert client.delete(f"/dilemmas/{dilemma['id']}").status_code == 204


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_missing_session_returns_404(client: TestClient, method: str) -> None:
    kwargs = {"json": {"thesis": "x"}} if method == "patch" else {}
    assert client.request(method, "/sessions/9999", **kwargs).status_code == 404
