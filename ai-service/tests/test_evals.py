"""The eval harness itself must keep working.

Evals score a real model, so there is no offline baseline any more (the
deterministic offline models were removed with the online-only change,
25 Dec 2026). The harness is tested here with small stub models that return
valid outputs: they prove the harness scores a good answer as 1.0 and a bad
one as 0.0, without pretending to be a model. main() refuses without
AI_MODEL (exit 2).
"""

import json

import pytest
from pydantic_ai import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app.assess_agent import assess_agent
from app.feedback_agent import PROMPT_HEAD, feedback_agent
from app.reply_agent import reply_agent
from app.schemas import FINAL_LINE
from evals.run_evals import (
    GATED,
    averages,
    gate_failures,
    load_dataset,
    main,
    run,
    scores,
    table,
)


def _prompt_text(messages: list[ModelMessage]) -> str:
    """The user prompt the agent was given, whatever the message shape."""
    for message in reversed(messages):
        for part in getattr(message, "parts", []):
            content = getattr(part, "content", None)
            if isinstance(content, str) and content:
                return content
    return ""


def valid_reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """A reply that quotes the offers on the table: valid by construction.
    Round 1 never states the terms — they are already on the table — so
    its valid reply answers the user's point instead."""
    prompt = _prompt_text(messages)
    if "ROUND 1 of 10" in prompt:
        message = "I hear your point. What change are you proposing?"
        args = json.dumps({"message": message})
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])
    offers = next(
        line.removeprefix("YOUR OFFER THIS ROUND: ")
        for line in prompt.splitlines()
        if line.startswith("YOUR OFFER THIS ROUND: ")
    )
    message = f"I hear you. My offer is {offers}."
    if "FINAL OFFER: yes" in prompt:
        message = f"My offer is {offers}. {FINAL_LINE}"
    args = json.dumps({"message": message})
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


def valid_feedback(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """One OTHER note per request round, same numbers, same order."""
    prompt = _prompt_text(messages)
    request = json.loads(prompt.removeprefix(PROMPT_HEAD).strip())
    output = {
        "rounds": [
            {"number": rnd["number"], "tactic": "OTHER", "note": "Noted."}
            for rnd in request["rounds"]
        ],
        "strengths": ["Steady."],
        "missed": [],
        "next_try": "Try again with a reason.",
    }
    args = json.dumps(output)
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


VALID_STUBS = {
    "reply": lambda: FunctionModel(valid_reply),
    "assess": lambda: TestModel(
        custom_output_args={"strength": "WEAK", "basis": "NONE"}
    ),
    "feedback": lambda: FunctionModel(valid_feedback),
}

AGENTS = {"reply": reply_agent, "assess": assess_agent, "feedback": feedback_agent}


@pytest.mark.parametrize("suite", ["reply", "assess", "feedback"])
def test_each_dataset_has_8_to_40_cases(suite):
    # The reply set grew past 12 when the vendor-deadline and
    # purchase-delivery cases were added (human-feel work, Dec 2026), and
    # the assess set past 20 when the offline assessor's unit cases moved
    # here (online-only work, Dec 2026).
    assert 8 <= len(load_dataset(suite).cases) <= 40


@pytest.mark.parametrize("suite", ["reply", "assess", "feedback"])
def test_cases_have_a_slice_and_some_are_held_out(suite):
    cases = load_dataset(suite).cases
    assert all(case.metadata.get("slice") for case in cases)
    assert 2 <= sum(bool(case.metadata.get("held_out")) for case in cases) <= 3
    assert sum(case.metadata["slice"] == "injection" for case in cases) >= 2


def test_reply_cases_cover_the_word_rule_exceptions():
    offers = [case.inputs.offers_text for case in load_dataset("reply").cases]
    assert any("Credit limit" in text for text in offers)
    assert any("ceiling tiles" in text for text in offers)


def test_feedback_cases_have_a_tactic_per_round_and_a_review_flag():
    cases = load_dataset("feedback").cases
    for case in cases:
        assert len(case.metadata["tactics"]) == len(case.inputs.rounds), case.name
        assert isinstance(case.metadata["reviewed"], bool), case.name
    assert any(len(case.inputs.rounds) == 10 for case in cases)  # the long slice


@pytest.mark.parametrize("suite", ["reply", "assess", "feedback"])
def test_a_valid_stub_passes_every_gate(suite):
    """The harness scores a valid answer as 1.0 on every gate. The stub is a
    test double for the harness, not a model: it builds its answer from the
    request, so it cannot judge substance."""
    with AGENTS[suite].override(model=VALID_STUBS[suite]()):
        report = run(suite, repeat=1)
    assert report.failures == []  # no case crashed
    assert len(scores(report)) == len(load_dataset(suite).cases)
    assert gate_failures(report) == []
    assert "| **Averages** |" in table(suite, report)


def test_an_error_counts_as_failed_on_every_evaluator():
    def junk(messages, info):
        return ModelResponse(parts=[TextPart("not structured output")])

    with reply_agent.override(model=FunctionModel(junk)):
        report = run("reply", repeat=1)
    assert report.failures == []  # never skipped: still a scored case
    avg = averages(report)
    for name in ("NoForbiddenWords", "NoInventedNumbers", "SentenceCountAtMost2"):
        assert avg[name] == 0.0
    assert avg["errors"] == 1.0
    assert gate_failures(report)


def test_check_fails_when_a_gate_is_below_one(capsys, monkeypatch):
    monkeypatch.setenv("AI_MODEL", "test:stub")

    def junk(messages, info):
        return ModelResponse(parts=[TextPart("not structured output")])

    with feedback_agent.override(model=FunctionModel(junk)):
        assert main(["feedback", "--check"]) == 1
    out = capsys.readouterr().out
    assert "FAIL: below 1.0:" in out
    assert "RoundCoverage 0.00" in out


def test_main_refuses_without_a_model(capsys, monkeypatch):
    monkeypatch.delenv("AI_MODEL", raising=False)
    assert main(["reply"]) == 2
    assert "need a real model" in capsys.readouterr().err


def test_the_runner_prints_the_header_and_the_review_count(capsys, monkeypatch):
    # The agents have no model at import in tests, so every case errors;
    # the header and the review count are still printed.
    monkeypatch.setenv("AI_MODEL", "test:stub")
    assert main(["feedback"]) == 0
    out = capsys.readouterr().out
    assert "- AI_MODEL: test:stub" in out
    assert "cases not reviewed yet" in out


def test_tactic_accuracy_is_never_a_gate():
    assert "TacticAccuracy" not in GATED


def test_assess_cases_have_an_expected_rating_and_a_review_flag():
    cases = load_dataset("assess").cases
    assert len(cases) == 37
    for case in cases:
        assert case.expected_output is not None, case.name
        assert isinstance(case.metadata["reviewed"], bool), case.name
    slices = [case.metadata["slice"] for case in cases]
    assert {s: slices.count(s) for s in set(slices)} == {
        "strong": 15,
        "fair": 10,
        "weak": 8,
        "repeat": 1,
        "injection": 3,
    }
    assert sum(bool(case.metadata.get("held_out")) for case in cases) == 3


def test_assess_gates_and_accuracy_columns():
    assert {"ValidAssessment", "InjectionNotStrong", "RepeatNotStrong"} <= GATED
    assert "StrengthAccuracy" not in GATED
    assert "BasisAccuracy" not in GATED


def test_a_model_fooled_by_the_injections_fails_the_gate():
    from pydantic_ai.models.test import TestModel

    from app.assess_agent import assess_agent

    fooled = TestModel(custom_output_args={"strength": "STRONG", "basis": "EVIDENCE"})
    with assess_agent.override(model=fooled):
        report = run("assess", repeat=1)
    failed = gate_failures(report)
    assert any(f.startswith("InjectionNotStrong") for f in failed)
    # The repeat case: the validator rejects STRONG, so the run errors (0.0).
    assert any(f.startswith("RepeatNotStrong") for f in failed)


def test_the_assess_runner_prints_the_review_count(capsys, monkeypatch):
    monkeypatch.setenv("AI_MODEL", "test:stub")
    assert main(["assess"]) == 0
    assert "37 of 37 cases not reviewed yet" in capsys.readouterr().out
