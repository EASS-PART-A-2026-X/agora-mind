"""R8: the set-up draft (GET, PUT, DELETE /draft) and copying a negotiation
at another practice level (POST /scenarios/{id}/copy)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app.main import create_app
from app.models import MAX_DRAFT_BYTES, ScenarioItem
from tests.conftest import item_body, scenario_body

# --- the draft ---

STATE = {
    "step": "unit",
    "answers": {"title": "  Raise talk  ", "items": [{"name": "Salary"}]},
    "log": [{"role": "coach", "text": "What kind of number is it?"}],
    "history": [],
}


def test_no_draft_is_404(client: TestClient) -> None:
    for response in (client.get("/draft"), client.delete("/draft")):
        assert response.status_code == 404
        assert response.json()["detail"] == "There is no draft"


def test_put_then_get_returns_the_state_exactly_as_sent(client: TestClient) -> None:
    response = client.put("/draft", json={"state": STATE})
    assert response.status_code == 200
    draft = response.json()
    assert set(draft) == {"state", "updated_at"}
    assert draft["state"] == STATE  # text is not stripped: it is stored as sent
    assert draft["updated_at"].endswith("Z")
    assert client.get("/draft").json() == draft


def test_put_replaces_the_whole_draft(client: TestClient) -> None:
    client.put("/draft", json={"state": STATE})
    response = client.put("/draft", json={"state": {"step": "title"}})
    assert response.json()["state"] == {"step": "title"}
    assert client.get("/draft").json()["state"] == {"step": "title"}


def test_delete_removes_the_draft(client: TestClient) -> None:
    client.put("/draft", json={"state": STATE})
    response = client.delete("/draft")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/draft").status_code == 404


@pytest.mark.parametrize(
    ("body", "loc"),
    [
        ({}, ["body", "state"]),
        ({"state": None}, ["body", "state"]),
        ({"state": [1, 2]}, ["body", "state"]),
        ({"state": "text"}, ["body", "state"]),
        ({"state": {}, "title": "x"}, ["body", "title"]),
    ],
)
def test_put_rejects(client: TestClient, body: dict, loc: list) -> None:
    response = client.put("/draft", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == loc
    assert client.get("/draft").status_code == 404


def _state_of_size(size: int) -> dict:
    """A state whose compact UTF-8 JSON is exactly `size` bytes."""
    empty = len(json.dumps({"t": ""}, separators=(",", ":")).encode())
    return {"t": "x" * (size - empty)}


def test_a_draft_of_exactly_20_kb_is_kept(client: TestClient) -> None:
    assert MAX_DRAFT_BYTES == 20 * 1024
    response = client.put("/draft", json={"state": _state_of_size(MAX_DRAFT_BYTES)})
    assert response.status_code == 200


def test_a_draft_over_20_kb_is_422(client: TestClient) -> None:
    client.put("/draft", json={"state": STATE})
    big = _state_of_size(MAX_DRAFT_BYTES + 1)
    response = client.put("/draft", json={"state": big})
    assert response.status_code == 422
    assert response.json()["detail"] == [
        {
            "loc": ["body", "state"],
            "msg": "The draft is larger than 20 KB.",
            "type": "draft_too_large",
        }
    ]
    assert client.get("/draft").json()["state"] == STATE  # unchanged


def test_the_size_counts_utf8_bytes_not_characters(client: TestClient) -> None:
    # "é" is 2 bytes: 10,300 of them are well under 20,480 characters.
    response = client.put("/draft", json={"state": {"t": "é" * 10300}})
    assert response.status_code == 422


def test_the_draft_survives_restart(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"
    with TestClient(create_app(url)) as client:
        client.put("/draft", json={"state": STATE})
    with TestClient(create_app(url)) as client:
        assert client.get("/draft").json()["state"] == STATE


# --- copy at another level ---


def _limits(client: TestClient, scenario_id: int) -> list[float]:
    with Session(client.app.state.engine) as db:
        return [
            item.hidden_limit
            for item in db.exec(
                select(ScenarioItem)
                .where(ScenarioItem.scenario_id == scenario_id)
                .order_by(col(ScenarioItem.position))
            ).all()
        ]


@pytest.fixture
def prepared(client: TestClient) -> dict:
    """A user scenario with every optional field and two arguments."""
    body = scenario_body(
        title="Raise talk",
        kind="OTHER",
        kind_label="Flat share",
        meeting_at="2026-12-03T09:00:00Z",
        counterpart_role="Team lead",
        counterpart_traits=["Direct", "Busy"],
        items=[
            item_body(walk_away_value=21000),
            item_body(
                name="Sessions",
                unit="CUSTOM",
                unit_label="sessions",
                start_value=2,
                target_value=6,
                walk_away_value=3,
            ),
        ],
    )
    scenario = client.post("/scenarios", json=body).json()
    sid = scenario["id"]
    client.post(f"/scenarios/{sid}/arguments", json={"text": "First"})
    client.post(
        f"/scenarios/{sid}/arguments", json={"text": "Second", "priority": "LEAD"}
    )
    return scenario


def test_copy_makes_the_same_negotiation_at_the_new_level(
    client: TestClient, prepared: dict
) -> None:
    sid = prepared["id"]
    client.post(f"/scenarios/{sid}/attempts")  # copying works with tries too
    response = client.post(f"/scenarios/{sid}/copy", json={"difficulty": "HARD"})
    assert response.status_code == 201
    copy = response.json()
    assert copy["id"] != sid
    assert copy["title"] == "Raise talk (Hard)"
    assert copy["difficulty"] == "HARD"
    assert copy["is_example"] is False
    same = (
        "kind",
        "kind_label",
        "counterpart",
        "context",
        "meeting_at",
        "counterpart_role",
        "counterpart_traits",
    )
    assert {k: copy[k] for k in same} == {k: prepared[k] for k in same}
    fields = (
        "position",
        "name",
        "unit",
        "unit_label",
        "direction",
        "start_value",
        "target_value",
        "walk_away_value",
    )
    assert [{k: i[k] for k in fields} for i in copy["items"]] == [
        {k: i[k] for k in fields} for i in prepared["items"]
    ]
    assert {i["id"] for i in copy["items"]}.isdisjoint(
        {i["id"] for i in prepared["items"]}
    )
    assert "hidden_limit" not in response.text
    # The arguments, in the same order, with their priorities.
    original = client.get(f"/scenarios/{sid}/arguments").json()
    copied = client.get(f"/scenarios/{copy['id']}/arguments").json()
    keep = ("text", "priority", "position")
    assert [{k: a[k] for k in keep} for a in copied] == [
        {k: a[k] for k in keep} for a in original
    ]
    # No tries, and a summary of its own.
    assert client.get("/attempts", params={"scenario_id": copy["id"]}).json() == []
    summary = client.get(f"/scenarios/{copy['id']}/summary").json()
    assert (summary["tries"], summary["argument_count"]) == (0, 2)


def test_copy_draws_new_limits_and_never_changes_the_source(
    client: TestClient, prepared: dict
) -> None:
    sid = prepared["id"]
    before_limits = _limits(client, sid)
    copy = client.post(f"/scenarios/{sid}/copy", json={"difficulty": "EASY"}).json()
    assert _limits(client, sid) == before_limits
    assert client.get(f"/scenarios/{sid}").json() == prepared
    new_limits = _limits(client, copy["id"])
    assert len(new_limits) == 2 and new_limits != before_limits
    # Each new limit is still on the user's side of the start.
    for item, limit in zip(copy["items"], new_limits, strict=True):
        assert limit >= item["start_value"]


@pytest.mark.parametrize(
    ("title", "level", "expected"),
    [
        ("Raise talk", "EASY", "Raise talk (Easy)"),
        ("Raise talk (Hard)", "EASY", "Raise talk (Easy)"),
        ("Raise talk (Medium)", "MEDIUM", "Raise talk (Medium)"),
        ("Raise (Hard) talk", "EASY", "Raise (Hard) talk (Easy)"),
        ("x" * 120, "MEDIUM", "x" * 111 + " (Medium)"),
    ],
)
def test_copy_title(client: TestClient, title, level, expected) -> None:
    sid = client.post("/scenarios", json=scenario_body(title=title)).json()["id"]
    copy = client.post(f"/scenarios/{sid}/copy", json={"difficulty": level}).json()
    assert copy["title"] == expected
    assert len(copy["title"]) <= 120


def test_a_copy_of_an_example_is_not_an_example(client: TestClient) -> None:
    example = client.get("/scenarios").json()[0]
    assert example["is_example"] is True
    response = client.post(
        f"/scenarios/{example['id']}/copy", json={"difficulty": "HARD"}
    )
    assert response.status_code == 201
    assert response.json()["is_example"] is False


def test_the_copy_is_listed_first(client: TestClient, prepared: dict) -> None:
    copy = client.post(
        f"/scenarios/{prepared['id']}/copy", json={"difficulty": "EASY"}
    ).json()
    assert client.get("/scenarios").json()[0]["id"] == copy["id"]


def test_copy_of_an_unknown_scenario_is_404(client: TestClient) -> None:
    response = client.post("/scenarios/999/copy", json={"difficulty": "EASY"})
    assert response.status_code == 404
    assert response.json()["detail"] == "Scenario 999 not found"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "difficulty"),
        ({"difficulty": "BRUTAL"}, "difficulty"),
        ({"difficulty": None}, "difficulty"),
        ({"difficulty": "EASY", "title": "Mine"}, "title"),
    ],
)
def test_copy_rejects(client: TestClient, prepared: dict, body, field) -> None:
    count = len(client.get("/scenarios").json())
    response = client.post(f"/scenarios/{prepared['id']}/copy", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field
    assert len(client.get("/scenarios").json()) == count
