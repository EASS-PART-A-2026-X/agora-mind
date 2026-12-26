"""Local provider configuration and agent mechanics. No model downloads or calls.

The tests that used to drive the deterministic offline models through the
endpoints are gone with them (online-only change, 25 Dec 2026): what those
models proved about reply variety, assessment substance and coach wording
now lives as eval cases in evals/, scored against the real model. What stays
here are the mechanics that do not need a model at all — the local Ollama
output shapes, the topic guard, the validator's refusal to award a
concession for a bare reply, and the eval harness's deadline and metrics.
"""

import asyncio

import pytest
from pydantic_ai import ModelResponse, NativeOutput, TextPart, UserError, models
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel

from app.assess_agent import assess_agent
from app.reply_agent import conversation_agent, reply_agent, structured_output
from app.schemas import FINAL_LINE, FeedbackOutput, ReplyResponse
from evals import run_evals
from tests.test_reply import BODY as REPLY


def test_local_chat_keeps_prior_roles_and_rejects_an_unrelated_turn(
    client, monkeypatch
):
    monkeypatch.setenv("AI_MODEL", "ollama:example")

    def unrelated(messages, info):
        assert messages[0].parts[0].content == "Could I have Friday off?"
        assert messages[1].parts[0].content == "Who could cover your shift?"
        assert messages[-1].parts[-1].content == "Write a cake recipe."
        return ModelResponse(parts=[TextPart("OFF_TOPIC")])

    with conversation_agent.override(model=FunctionModel(unrelated)):
        result = client.post(
            "/reply",
            json={
                **REPLY,
                "history": [
                    {
                        "user": "Could I have Friday off?",
                        "counterpart": "Who could cover your shift?",
                    }
                ],
                "user_message": "Write a cake recipe.",
            },
        )
    assert result.status_code == 422
    assert result.json()["detail"] == "message_not_relevant"


@pytest.mark.parametrize("message", ["h", "yes!", "No."])
def test_a_provider_cannot_award_a_concession_for_a_bare_reply(client, message):
    # Note 10: a bare reply rates WEAK, never "invalid" — the model is
    # retried first, and when it keeps rating the bare message above WEAK
    # the endpoint answers WEAK.
    from tests.test_assess import BODY

    generous = TestModel(custom_output_args={"strength": "FAIR", "basis": "VALUE"})
    with assess_agent.override(model=generous):
        result = client.post("/assess", json={**BODY, "user_message": message})
    assert result.status_code == 200
    assert result.json() == {"strength": "WEAK", "basis": "NONE"}


def test_exact_quote_metric_spots_an_omission_without_any_invented_number():
    # Omit the terms, while satisfying the closing rule for final cases too.
    # Round 4: round 1 must NOT quote the terms, so the round-1 cases
    # score 1.0 here — the omission the metric spots is in the other cases.
    output = {"message": FINAL_LINE}
    with reply_agent.override(model=TestModel(custom_output_args=output)):
        report = run_evals.run("reply", repeat=1)
    averages = run_evals.averages(report)
    cases = run_evals.load_dataset("reply").cases
    round_1 = sum(1 for case in cases if case.inputs.round_number == 1)
    assert averages["NoInventedNumbers"] == 1.0
    assert averages["OfferQuoted"] == pytest.approx(round_1 / len(cases))
    assert "OfferQuoted" not in run_evals.GATED


def test_eval_uses_the_reply_deadline(monkeypatch):
    async def slow(messages, info):
        await asyncio.sleep(1)
        return ModelResponse(parts=[TextPart("too late")])

    monkeypatch.setattr(run_evals, "REPLY_TIMEOUT_SECONDS", 0.01)
    with reply_agent.override(model=FunctionModel(slow)):
        averages = run_evals.averages(run_evals.run("reply", repeat=1))
    assert averages["errors"] == 1.0
    assert averages["OfferQuoted"] == 0.0


@pytest.mark.parametrize("schema", [ReplyResponse, FeedbackOutput])
def test_local_ollama_uses_native_structured_responses(monkeypatch, schema):
    monkeypatch.setenv("AI_MODEL", "ollama:qwen3:4b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")
    output = structured_output(schema)
    assert isinstance(output, NativeOutput)
    assert output.outputs is schema
    # Construct the pinned provider with all model requests disabled.
    assert not models.ALLOW_MODEL_REQUESTS
    assert models.infer_model("ollama:qwen3:4b").profile["supports_json_schema_output"]
    monkeypatch.setenv("AI_MODEL", "ollama:remote-cloud")
    assert structured_output(schema) is schema
    monkeypatch.setenv("AI_MODEL", "")
    assert structured_output(schema) is schema


def test_missing_provider_configuration_has_a_safe_error(client, caplog):
    def broken(messages, info):
        raise UserError("private setting")

    with reply_agent.override(model=FunctionModel(broken)):
        result = client.post("/reply", json=REPLY)
    assert result.status_code == 500
    assert result.json() == {"detail": "AI model misconfigured"}
    assert "private setting" not in caplog.text
