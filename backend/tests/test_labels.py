"""Kind OTHER with kind_label, unit CUSTOM with unit_label, GET /labels and
POST /items/check with its plain-sentence 422s."""

import math
import random

import pytest
from fastapi.testclient import TestClient

from app.counterpart import format_offers, scripted_offer
from app.limits import UNIT_STEPS, generate_limit, round_to_step
from app.models import Difficulty, Direction, Unit, format_value
from tests.conftest import item_body, scenario_body

# --- kind OTHER needs a kind_label ---


def test_other_with_a_label_is_created(client: TestClient) -> None:
    body = scenario_body(kind="OTHER", kind_label="  Flat share  ")
    response = client.post("/scenarios", json=body)
    assert response.status_code == 201
    assert response.json()["kind"] == "OTHER"
    assert response.json()["kind_label"] == "Flat share"


@pytest.mark.parametrize("label", [None, "", "   "])
def test_other_needs_a_label(client: TestClient, label) -> None:
    body = scenario_body(kind="OTHER")
    if label is not None:
        body["kind_label"] = label
    response = client.post("/scenarios", json=body)
    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert error["loc"] == ["body", "kind_label"]
    assert error["type"] == "kind_label_missing"
    assert "since you chose Other" in error["msg"]


def test_a_label_with_another_kind_is_422(client: TestClient) -> None:
    response = client.post(
        "/scenarios", json=scenario_body(kind="JOB_TERMS", kind_label="Raise")
    )
    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert error["loc"] == ["body", "kind_label"]
    assert error["type"] == "kind_label_not_allowed"


def test_other_kind_label_too_long_is_422(client: TestClient) -> None:
    body = scenario_body(kind="OTHER", kind_label="x" * 31)
    response = client.post("/scenarios", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "kind_label"]


def test_kind_label_is_measured_after_stripping(client: TestClient) -> None:
    body = scenario_body(kind="OTHER", kind_label=" " + "x" * 30 + " ")
    assert client.post("/scenarios", json=body).status_code == 201


def test_non_other_kind_label_defaults_to_empty(scenario: dict) -> None:
    assert scenario["kind_label"] == ""


def test_patch_to_other_needs_a_label(client: TestClient, scenario: dict) -> None:
    url = f"/scenarios/{scenario['id']}"
    response = client.patch(url, json={"kind": "OTHER"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "kind_label"]
    assert client.get(url).json()["kind"] == "JOB_TERMS"  # nothing applied
    response = client.patch(url, json={"kind": "OTHER", "kind_label": "Lease"})
    assert response.status_code == 200
    assert (response.json()["kind"], response.json()["kind_label"]) == (
        "OTHER",
        "Lease",
    )


def test_patch_label_alone_follows_the_stored_kind(
    client: TestClient, scenario: dict
) -> None:
    url = f"/scenarios/{scenario['id']}"
    response = client.patch(url, json={"kind_label": "Lease"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "kind_label_not_allowed"
    client.patch(url, json={"kind": "OTHER", "kind_label": "Lease"})
    response = client.patch(url, json={"kind_label": "Sublet"})
    assert response.json()["kind_label"] == "Sublet"
    response = client.patch(url, json={"kind_label": ""})
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "kind_label_missing"


def test_patch_away_from_other_clears_the_label(
    client: TestClient,
) -> None:
    body = scenario_body(kind="OTHER", kind_label="Lease")
    scenario_id = client.post("/scenarios", json=body).json()["id"]
    response = client.patch(f"/scenarios/{scenario_id}", json={"kind": "PURCHASE"})
    assert response.status_code == 200
    assert (response.json()["kind"], response.json()["kind_label"]) == (
        "PURCHASE",
        "",
    )


def test_kind_label_may_change_after_attempts(client: TestClient) -> None:
    body = scenario_body(kind="OTHER", kind_label="Lease")
    scenario_id = client.post("/scenarios", json=body).json()["id"]
    client.post(f"/scenarios/{scenario_id}/attempts")
    url = f"/scenarios/{scenario_id}"
    response = client.patch(url, json={"kind_label": "Sublet"})
    assert response.status_code == 200
    assert response.json()["kind_label"] == "Sublet"
    # The body is checked first: a bad label is a 422, not the attempts 409.
    assert client.patch(url, json={"kind_label": ""}).status_code == 422
    assert client.patch(url, json={"kind": "PURCHASE"}).status_code == 409


# --- unit CUSTOM needs a unit_label ---


def test_custom_unit_with_a_label_is_created(client: TestClient) -> None:
    item = item_body(
        name="Coaching", unit="CUSTOM", unit_label=" sessions ", start_value=0,
        target_value=6, walk_away_value=2,
    )  # fmt: skip
    response = client.post("/scenarios", json=scenario_body(items=[item]))
    assert response.status_code == 201
    [created] = response.json()["items"]
    assert (created["unit"], created["unit_label"]) == ("CUSTOM", "sessions")


def test_custom_unit_needs_a_label(client: TestClient) -> None:
    item = item_body(unit="CUSTOM")
    response = client.post("/scenarios", json=scenario_body(items=[item]))
    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert error["loc"] == ["body", "items", 0, "unit_label"]
    assert error["type"] == "unit_label_missing"


@pytest.mark.parametrize("unit", ["CURRENCY", "DAYS", "COUNT"])
def test_a_unit_label_with_another_unit_is_422(client: TestClient, unit) -> None:
    item = item_body(unit=unit, unit_label="sessions")
    response = client.post("/scenarios", json=scenario_body(items=[item]))
    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert error["loc"] == ["body", "items", 0, "unit_label"]
    assert error["type"] == "unit_label_not_allowed"


def test_unit_label_too_long_is_422(client: TestClient) -> None:
    item = item_body(unit="CUSTOM", unit_label="x" * 21)
    response = client.post("/scenarios", json=scenario_body(items=[item]))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "items", 0, "unit_label"]


# --- CUSTOM rounds with step 1 ---


def test_custom_step_is_one() -> None:
    assert UNIT_STEPS[Unit.CUSTOM] == 1.0
    assert round_to_step(3.4, Unit.CUSTOM) == 3.0
    assert round_to_step(3.6, Unit.CUSTOM) == 4.0


@pytest.mark.parametrize("direction", [Direction.MORE, Direction.LESS])
@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_custom_limits_and_offers_are_whole_numbers(direction, difficulty) -> None:
    start, target = (2, 13) if direction is Direction.MORE else (13, 2)
    rng = random.Random(7)
    for _ in range(50):
        limit = generate_limit(start, target, direction, difficulty, Unit.CUSTOM, rng)
        assert limit.is_integer()
        previous = None
        for number in range(1, 11):
            offer = scripted_offer(
                start, limit, direction, Unit.CUSTOM, number, difficulty
            )
            assert offer.is_integer()
            if previous is not None:
                assert (offer >= previous) == (direction is Direction.MORE) or (
                    offer == previous
                )
            previous = offer
        assert previous == limit


def test_custom_offer_rounds_toward_start() -> None:
    # MEDIUM: round 2 is a fifth of the way: 0 + 0.2 * 7 = 1.4 -> 1 (toward 0).
    assert scripted_offer(0, 7, Direction.MORE, Unit.CUSTOM, 2, Difficulty.MEDIUM) == 1
    # LESS: 10 - 0.2 * 7 = 8.6 -> 9 (toward 10).
    assert scripted_offer(10, 3, Direction.LESS, Unit.CUSTOM, 2, Difficulty.MEDIUM) == 9


def test_custom_offers_through_the_api(client: TestClient) -> None:
    item = item_body(
        name="Coaching", unit="CUSTOM", unit_label="sessions", start_value=1,
        target_value=12, walk_away_value=4,
    )  # fmt: skip
    scenario = client.post(
        "/scenarios", json=scenario_body(difficulty="HARD", items=[item])
    ).json()
    attempt = client.post(f"/scenarios/{scenario['id']}/attempts").json()
    for n in range(8):
        response = client.post(
            f"/attempts/{attempt['id']}/rounds", json={"user_message": f"m{n}"}
        )
        assert response.status_code == 201
        [offer] = response.json()["counterpart_offer"]
        assert math.isclose(offer["value"], round(offer["value"]))
    assert "sessions" in response.json()["counterpart_message"]


def test_format_value_with_a_unit_label() -> None:
    assert format_value(3, Unit.CUSTOM, "sessions") == "3 sessions"
    assert format_value(1500, Unit.CUSTOM, "km") == "1,500 km"
    assert format_value(3, Unit.CUSTOM) == "3"
    assert (
        format_offers([("Coaching", Unit.CUSTOM, 3, "sessions")])
        == "Coaching 3 sessions"
    )


# --- GET /labels ---


def test_labels_start_with_the_seed_labels(client: TestClient) -> None:
    # The seeds use no OTHER kind; one seed uses the CUSTOM unit label "GB".
    assert client.get("/labels").json() == {"kind_labels": [], "unit_labels": ["GB"]}


def test_labels_are_distinct_and_sorted(client: TestClient) -> None:
    def custom(name: str, label: str) -> dict:
        return item_body(name=name, unit="CUSTOM", unit_label=label)

    for kind_label, unit_labels in (
        ("Lease", ["sessions", "km"]),
        ("lease", ["Sessions"]),
        ("Flat share", ["rooms"]),
    ):
        items = [custom(f"Item {i}", u) for i, u in enumerate(unit_labels)]
        body = scenario_body(kind="OTHER", kind_label=kind_label, items=items)
        assert client.post("/scenarios", json=body).status_code == 201
    assert client.get("/labels").json() == {
        "kind_labels": ["Flat share", "Lease"],
        "unit_labels": ["GB", "km", "rooms", "sessions"],
    }


# --- POST /items/check ---


def check(client: TestClient, **overrides):
    return client.post("/items/check", json=item_body(**overrides))


def test_check_a_good_item(client: TestClient) -> None:
    response = check(client, walk_away_value=21000)
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_check_a_good_custom_item(client: TestClient) -> None:
    response = check(client, unit="CUSTOM", unit_label="sessions")
    assert response.json() == {"ok": True}


def _only_error(response) -> dict:
    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert set(error) == {"loc", "msg", "type"}
    return error


@pytest.mark.parametrize(
    ("overrides", "error_type", "msg"),
    [
        (
            {"start_value": 18000, "target_value": 18000},
            "target_not_better",
            "Your target should be above what you have now (18,000), "
            "since you want more.",
        ),
        (
            {"direction": "LESS", "unit": "DAYS", "start_value": 30,
             "target_value": 45},
            "target_not_better",
            "Your target should be below what you have now (30 days), "
            "since you want less.",
        ),
        (
            {"unit": "PERCENT", "start_value": 5, "target_value": 120},
            "percent_over_100",
            "A percentage can't be more than 100%, so keep what you have now "
            "and your target at 100 or below.",
        ),
        (
            {"start_value": 18000, "target_value": 21000, "walk_away_value": 17000},
            "floor_out_of_range",
            "Your floor should be between what you have now (18,000) "
            "and your target (21,000).",
        ),
        (
            {"unit": "CUSTOM", "unit_label": "sessions", "start_value": 2,
             "target_value": 6, "walk_away_value": 8},
            "floor_out_of_range",
            "Your floor should be between what you have now (2 sessions) "
            "and your target (6 sessions).",
        ),
    ],
)  # fmt: skip
def test_check_rejects_with_a_plain_sentence(
    client: TestClient, overrides, error_type, msg
) -> None:
    error = _only_error(check(client, **overrides))
    assert error == {"loc": ["body"], "msg": msg, "type": error_type}


@pytest.mark.parametrize(
    ("overrides", "error_type"),
    [
        ({"unit": "CUSTOM"}, "unit_label_missing"),
        ({"unit_label": "sessions"}, "unit_label_not_allowed"),
    ],
)
def test_check_rejects_a_mismatched_unit_label(
    client: TestClient, overrides, error_type
) -> None:
    error = _only_error(check(client, **overrides))
    assert error["loc"] == ["body", "unit_label"]
    assert error["type"] == error_type
    assert error["msg"].startswith(("Say how this is counted", "Only a custom unit"))


def test_check_same_sentence_as_create(client: TestClient) -> None:
    bad = item_body(start_value=100, target_value=200, walk_away_value=300)
    from_check = _only_error(client.post("/items/check", json=bad))
    response = client.post("/scenarios", json=scenario_body(items=[bad]))
    from_create = _only_error(response)
    assert from_create["loc"] == ["body", "items", 0]
    assert from_create["msg"] == from_check["msg"]
    assert from_create["type"] == from_check["type"] == "floor_out_of_range"


def test_check_rejects_unknown_fields_and_bad_values(client: TestClient) -> None:
    body = item_body() | {"hidden_limit": 1}
    assert _only_error(client.post("/items/check", json=body))["loc"] == [
        "body",
        "hidden_limit",
    ]
    assert _only_error(check(client, name=""))["loc"] == ["body", "name"]
    error = _only_error(check(client, start_value=-1, walk_away_value=0))
    assert error["loc"] == ["body", "start_value"]


def test_check_stores_nothing(client: TestClient) -> None:
    before = client.get("/scenarios").json()
    check(client)
    assert client.get("/scenarios").json() == before
