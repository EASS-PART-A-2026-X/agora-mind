"""R7: saved labels (POST and DELETE /labels, merged into GET /labels),
and difficulty on create and after a try. (Pictures: test_profile.py.)"""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import item_body, scenario_body


def save(client: TestClient, kind: str, text: str):
    return client.post("/labels", json={"kind": kind, "text": text})


def test_save_a_label_and_see_it_offered(client: TestClient) -> None:
    response = save(client, "kind", "  Flat share  ")
    assert response.status_code == 201
    row = response.json()
    assert set(row) == {"id", "kind", "text", "created_at"}
    assert (row["kind"], row["text"]) == ("kind", "Flat share")
    assert row["created_at"].endswith("Z")
    labels = client.get("/labels").json()
    assert labels["kind_labels"] == ["Flat share"]
    assert labels == {"kind_labels": ["Flat share"], "unit_labels": ["GB"]}


def test_saving_again_is_idempotent_ignoring_case(client: TestClient) -> None:
    first = save(client, "unit", "sessions").json()
    again = save(client, "unit", "SESSIONS")
    assert again.status_code == 200
    assert again.json() == first  # the existing row, spelling unchanged
    assert client.get("/labels").json()["unit_labels"] == ["GB", "sessions"]


def test_the_same_text_may_be_saved_for_each_kind(client: TestClient) -> None:
    assert save(client, "kind", "Hours").status_code == 201
    assert save(client, "unit", "hours").status_code == 201
    assert client.get("/labels").json() == {
        "kind_labels": ["Hours"],
        "unit_labels": ["GB", "hours"],
    }


def test_saved_and_used_labels_are_merged(client: TestClient) -> None:
    body = scenario_body(
        kind="OTHER",
        kind_label="lease",
        items=[item_body(unit="CUSTOM", unit_label="km")],
    )
    assert client.post("/scenarios", json=body).status_code == 201
    save(client, "kind", "Lease")  # the saved spelling wins
    save(client, "kind", "Flat share")
    save(client, "unit", "sessions")
    labels = client.get("/labels").json()
    assert labels["kind_labels"] == ["Flat share", "Lease"]
    assert labels["unit_labels"] == ["GB", "km", "sessions"]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"kind": "kind", "text": ""}, "text"),
        ({"kind": "kind", "text": "   "}, "text"),
        ({"kind": "kind", "text": "x" * 31}, "text"),
        ({"kind": "unit", "text": "x" * 21}, "text"),
        ({"kind": "colour", "text": "Red"}, "kind"),
        ({"kind": "kind"}, "text"),
        ({"kind": "kind", "text": "A", "id": 3}, "id"),
    ],
)
def test_invalid_labels_are_422(client: TestClient, body: dict, field: str) -> None:
    response = client.post("/labels", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field


def test_a_kind_name_may_be_30_and_a_unit_name_20(client: TestClient) -> None:
    assert save(client, "kind", "x" * 30).status_code == 201
    assert save(client, "unit", "y" * 20).status_code == 201
    long_unit = save(client, "unit", "z" * 21).json()["detail"][0]
    assert long_unit["type"] == "unit_label_too_long"
    assert long_unit["msg"] == "A unit name can be at most 20 characters; shorten it."


def test_delete_a_saved_label(client: TestClient) -> None:
    row = save(client, "kind", "Flat share").json()
    response = client.delete(f"/labels/{row['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/labels").json() == {"kind_labels": [], "unit_labels": ["GB"]}
    again = client.delete(f"/labels/{row['id']}")
    assert again.status_code == 404
    assert again.json()["detail"] == f"Label {row['id']} not found"


def test_deleting_a_saved_label_keeps_one_in_use(client: TestClient) -> None:
    body = scenario_body(kind="OTHER", kind_label="Lease")
    client.post("/scenarios", json=body)
    row = save(client, "kind", "Lease").json()
    client.delete(f"/labels/{row['id']}")
    assert client.get("/labels").json()["kind_labels"] == ["Lease"]


# --- difficulty: optional on create, locked after the first try ---


def test_create_without_difficulty_is_medium(client: TestClient) -> None:
    body = scenario_body()
    del body["difficulty"]
    response = client.post("/scenarios", json=body)
    assert response.status_code == 201
    assert response.json()["difficulty"] == "MEDIUM"


def test_difficulty_changes_before_the_first_try_only(client: TestClient) -> None:
    sid = client.post("/scenarios", json=scenario_body()).json()["id"]
    before = client.patch(f"/scenarios/{sid}", json={"difficulty": "HARD"})
    assert before.status_code == 200
    assert before.json()["difficulty"] == "HARD"
    client.post(f"/scenarios/{sid}/attempts")
    after = client.patch(f"/scenarios/{sid}", json={"difficulty": "EASY"})
    assert after.status_code == 409
    assert after.json()["detail"] == (
        f"Scenario {sid} has attempts and can no longer be edited"
    )
    assert client.get(f"/scenarios/{sid}").json()["difficulty"] == "HARD"
