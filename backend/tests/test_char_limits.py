"""Round 6: character limits on what the user types.

A round message is at most 500 characters, a scenario's notes (context) at
most 1000, a saved argument at most 300 (that one already was). The backend
rejects longer values with 422 — the frontend stops typing there, but the
API never trusts the client alone.
"""

from fastapi.testclient import TestClient

from tests.conftest import item_body, scenario_body
from tests.test_attempts import new_attempt


def _scenario(client: TestClient) -> dict:
    return client.post("/scenarios", json=scenario_body()).json()


def test_round_message_at_the_limit_is_a_round(client: TestClient) -> None:
    attempt = new_attempt(client, _scenario(client)["id"])
    response = client.post(
        f"/attempts/{attempt['id']}/rounds", json={"user_message": "x" * 500}
    )
    assert response.status_code == 201, response.text
    assert response.json()["user_message"] == "x" * 500


def test_round_message_over_the_limit_is_422(client: TestClient) -> None:
    attempt = new_attempt(client, _scenario(client)["id"])
    response = client.post(
        f"/attempts/{attempt['id']}/rounds", json={"user_message": "x" * 501}
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "user_message"
    assert client.get(f"/attempts/{attempt['id']}").json()["rounds_used"] == 0


def test_fork_message_over_the_limit_is_422(client: TestClient) -> None:
    scenario = _scenario(client)
    attempt = new_attempt(client, scenario["id"])
    assert (
        client.post(f"/attempts/{attempt['id']}/rounds", json={"user_message": "hi"})
    ).status_code == 201
    response = client.post(
        f"/attempts/{attempt['id']}/fork",
        json={"from_round": 1, "user_message": "x" * 501},
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "user_message"


def test_notes_at_the_limit_are_saved(client: TestClient) -> None:
    body = scenario_body(context="x" * 1000)
    response = client.post("/scenarios", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["context"] == "x" * 1000


def test_notes_over_the_limit_are_422(client: TestClient) -> None:
    body = scenario_body(context="x" * 1001)
    response = client.post("/scenarios", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "context"


def test_notes_update_over_the_limit_is_422(client: TestClient) -> None:
    scenario = _scenario(client)
    response = client.patch(
        f"/scenarios/{scenario['id']}", json={"context": "x" * 1001}
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "context"


def test_argument_at_the_limit_is_saved(client: TestClient) -> None:
    scenario = _scenario(client)
    response = client.post(
        f"/scenarios/{scenario['id']}/arguments", json={"text": "x" * 300}
    )
    assert response.status_code == 201, response.text


def test_argument_over_the_limit_is_422(client: TestClient) -> None:
    scenario = _scenario(client)
    response = client.post(
        f"/scenarios/{scenario['id']}/arguments", json={"text": "x" * 301}
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "text"
