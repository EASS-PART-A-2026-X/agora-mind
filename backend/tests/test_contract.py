"""The backend's copy of the AI service contract must match what it publishes.

A snapshot is only as fresh as its last regeneration: regenerate it after every
ai-service change (Lecture 7):

    cd ai-service
    uv run python -c "import json; from app.main import app; \
print(json.dumps(app.openapi()))" > ../backend/tests/ai_openapi.json
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.ai_client import AssessOutput, FeedbackResponse, ReplyResponse
from app.counterpart import Reaction
from app.models import RoundCreate
from app.routers.attempts import HISTORY_TURNS
from tests.conftest import scenario_body
from tests.test_attempts import new_attempt

SNAPSHOT = Path(__file__).parent / "ai_openapi.json"
PUBLISHED = json.loads(SNAPSHOT.read_text())
SCHEMAS = PUBLISHED["components"]["schemas"]


IGNORED = ("title", "description", "default")


def fields(schema: dict) -> dict:
    """Field names, types and limits. Titles, descriptions and defaults don't
    matter; a reference to another model is compared by its own fields."""
    return {
        name: {k: v for k, v in rules.items() if k not in IGNORED}
        for name, rules in schema["properties"].items()
    }


def resolve(rules: dict, defs: dict) -> dict:
    """The rules with any $ref (also inside `items`) replaced by its fields."""
    out = dict(rules)
    if "$ref" in out:
        return fields(defs[out.pop("$ref").rsplit("/", 1)[-1]])
    if "items" in out:
        out["items"] = resolve(out["items"], defs)
    return out


def test_snapshot_is_an_openapi_document():
    assert SNAPSHOT.read_text().startswith('{"openapi":')
    assert "/reply" in PUBLISHED["paths"]


def test_reply_response_matches():
    # Each field we read must exist on their side with the same type and limits.
    ours = fields(ReplyResponse.model_json_schema())
    theirs = fields(SCHEMAS["ReplyResponse"])
    assert {name: theirs.get(name) for name in ours} == ours


def test_reply_request_has_exactly_the_fields_we_send(client: TestClient, monkeypatch):
    import httpx

    from app.ai_client import AIClient, get_ai_client

    sent: list[dict] = []

    def record(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"message": "Salary 20,000, Price 500."})

    client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
        "http://ai-service", transport=httpx.MockTransport(record)
    )
    scenario = client.post("/scenarios", json=scenario_body()).json()
    attempt_id = new_attempt(client, scenario["id"])["id"]
    client.post(f"/attempts/{attempt_id}/rounds", json={"user_message": "hi"})
    client.app.dependency_overrides.clear()

    request = SCHEMAS["ReplyRequest"]
    # `reaction` is optional and omitted when it is NONE, as on every round 1.
    assert set(sent[0]) == set(request["properties"]) - {"reaction"}
    assert "reaction" not in request["required"]
    assert set(request["required"]) <= set(sent[0])


def test_reaction_values_match():
    reaction = SCHEMAS["ReplyRequest"]["properties"]["reaction"]
    assert set(reaction["enum"]) == {r.value for r in Reaction}
    assert reaction["default"] == "NONE"


def _record_round_2(client: TestClient, assess: dict) -> dict[str, list[dict]]:
    """Send two rounds on EASY with /assess answering `assess`; the bodies sent."""
    import httpx

    from app.ai_client import AIClient, get_ai_client

    sent: dict[str, list[dict]] = {"/assess": [], "/reply": []}

    def record(request: httpx.Request) -> httpx.Response:
        sent[request.url.path].append(json.loads(request.content))
        if request.url.path == "/assess":
            return httpx.Response(200, json=assess)
        return httpx.Response(200, json={"message": "Salary 20,000, Price 500."})

    client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
        "http://ai-service", transport=httpx.MockTransport(record)
    )
    scenario = client.post("/scenarios", json=scenario_body(difficulty="EASY")).json()
    attempt_id = new_attempt(client, scenario["id"])["id"]
    for text in ("hi", "Comparable salaries are higher."):
        client.post(f"/attempts/{attempt_id}/rounds", json={"user_message": text})
    client.app.dependency_overrides.clear()
    return sent


def test_a_moved_round_sends_reaction_in_the_published_schema(client: TestClient):
    sent = _record_round_2(client, {"strength": "STRONG", "basis": "EVIDENCE"})
    body = sent["/reply"][1]
    assert body["reaction"] == "MOVED"
    assert set(body) == set(SCHEMAS["ReplyRequest"]["properties"])


def test_assess_output_matches():
    ours = AssessOutput.model_json_schema()
    theirs = SCHEMAS["AssessOutput"]
    assert set(ours["properties"]) == set(theirs["properties"])
    assert set(ours["required"]) == set(theirs["required"])
    for name in ours["properties"]:
        rules = resolve_enum(ours["properties"][name], ours.get("$defs", {}))
        assert set(rules) == set(theirs["properties"][name]["enum"]), name


def resolve_enum(rules: dict, defs: dict) -> list[str]:
    if "$ref" in rules:
        rules = defs[rules["$ref"].rsplit("/", 1)[-1]]
    return rules["enum"]


def test_assess_request_has_exactly_the_fields_we_send(client: TestClient):
    sent = _record_round_2(client, {"strength": "WEAK", "basis": "NONE"})
    [body] = sent["/assess"]
    schema = SCHEMAS["AssessRequest"]
    assert set(body) == set(schema["properties"])
    assert set(schema["required"]) <= set(body)
    assert body["round_number"] == 2


def test_assess_request_limits_fit_what_we_send():
    request = fields(SCHEMAS["AssessRequest"])
    ours = RoundCreate.model_json_schema()["properties"]["user_message"]
    # The AI service still accepts up to 2000, but a round message is at
    # most 500 characters (round 6): what we send must fit, not match.
    assert request["user_message"]["maxLength"] == 2000
    assert ours["maxLength"] == 500
    assert ours["maxLength"] <= request["user_message"]["maxLength"]
    assert request["round_number"]["minimum"] == 2  # round 1 is never assessed
    assert request["round_number"]["maximum"] == 10
    assert HISTORY_TURNS <= request["history"]["maxItems"]
    # The previous round's offers, formatted like offers_text.
    reply = fields(SCHEMAS["ReplyRequest"])
    assert request["offers_on_table"]["maxLength"] == reply["offers_text"]["maxLength"]
    assert request["offers_on_table"]["minLength"] == 1


def test_reply_request_limits_fit_what_we_send():
    request = fields(SCHEMAS["ReplyRequest"])
    turn = fields(SCHEMAS["HistoryTurn"])
    # The user's message: the AI service accepts up to 2000, but a round
    # message is at most 500 characters (round 6) — fit, not equality.
    ours = RoundCreate.model_json_schema()["properties"]["user_message"]
    assert request["user_message"]["maxLength"] == 2000
    assert ours["maxLength"] == 500
    assert ours["maxLength"] <= request["user_message"]["maxLength"]
    assert turn["user"]["maxLength"] == 2000
    # The history: at most HISTORY_TURNS turns, each reply cut to 400 characters.
    assert HISTORY_TURNS <= request["history"]["maxItems"]
    assert turn["counterpart"]["maxLength"] == 400
    assert request["round_number"]["maximum"] == 10


def test_feedback_response_matches():
    ours_schema = FeedbackResponse.model_json_schema()
    ours = {
        name: resolve(rules, ours_schema.get("$defs", {}))
        for name, rules in fields(ours_schema).items()
    }
    theirs = {
        name: resolve(rules, SCHEMAS)
        for name, rules in fields(SCHEMAS["FeedbackResponse"]).items()
    }
    assert ours == theirs


def test_feedback_request_has_exactly_the_fields_we_send(client: TestClient):
    import httpx

    from app.ai_client import AIClient, get_ai_client

    sent: list[dict] = []

    def record(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/reply":  # the round needs the AI service
            return httpx.Response(200, json={"message": "Let's talk."})
        if request.url.path == "/feedback":
            sent.append(json.loads(request.content))
        return httpx.Response(503)

    client.app.dependency_overrides[get_ai_client] = lambda: AIClient(
        "http://ai-service", transport=httpx.MockTransport(record)
    )
    scenario = client.post("/scenarios", json=scenario_body()).json()
    client.post(f"/scenarios/{scenario['id']}/arguments", json={"text": "A point"})
    attempt_id = new_attempt(client, scenario["id"])["id"]
    client.post(f"/attempts/{attempt_id}/rounds", json={"user_message": "hi"})
    client.post(f"/attempts/{attempt_id}/close", json={"outcome": "DEAL"})
    client.post(f"/attempts/{attempt_id}/feedback")
    client.app.dependency_overrides.clear()

    body = sent[0]
    for model, part in (
        ("FeedbackRequest", body),
        ("FeedbackItem", body["items"][0]),
        ("FeedbackArgument", body["arguments"][0]),
        ("FeedbackRound", body["rounds"][0]),
    ):
        schema = SCHEMAS[model]
        assert set(part) == set(schema["properties"]), model
        assert set(schema.get("required", [])) <= set(part), model


def test_feedback_request_limits_fit_what_we_send():
    from app.routers.feedback import MAX_COUNTERPART_MESSAGE, MAX_OFFERS_TEXT

    request = fields(SCHEMAS["FeedbackRequest"])
    rnd = fields(SCHEMAS["FeedbackRound"])
    item = fields(SCHEMAS["FeedbackItem"])
    argument = fields(SCHEMAS["FeedbackArgument"])
    assert request["rounds"]["maxItems"] == 10
    assert request["items"]["maxItems"] == 6
    assert request["arguments"]["maxItems"] == 10
    assert rnd["user_message"]["maxLength"] == 2000
    assert rnd["counterpart_message"]["maxLength"] == MAX_COUNTERPART_MESSAGE
    assert rnd["offers_text"]["maxLength"] == MAX_OFFERS_TEXT
    assert item["name"]["maxLength"] >= 60  # the backend's item name limit
    assert argument["text"]["maxLength"] == 300


def test_feedback_round_assessment_fields_match():
    from app.models import Assessment, Strength

    rnd = SCHEMAS["FeedbackRound"]["properties"]
    assert set(rnd["assessment"]["enum"]) == {a.value for a in Assessment}
    assert "assessment" not in SCHEMAS["FeedbackRound"].get("required", [])
    strength = rnd["argument_strength"]
    enums = [s for s in strength["anyOf"] if "enum" in s]
    assert [set(s["enum"]) for s in enums] == [{s.value for s in Strength}]
    assert {"type": "null"} in strength["anyOf"]
    assert rnd["moved"]["type"] == "boolean"
    assert "moved" not in SCHEMAS["FeedbackRound"].get("required", [])
