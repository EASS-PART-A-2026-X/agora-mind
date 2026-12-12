"""The eval harness itself must keep working (CI runs it with the offline models)."""

import pytest
from pydantic_ai import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel

from app.feedback_agent import feedback_agent
from app.reply_agent import reply_agent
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


@pytest.mark.parametrize("suite", ["reply", "feedback"])
def test_each_dataset_has_8_to_10_cases(suite):
    assert 8 <= len(load_dataset(suite).cases) <= 10


@pytest.mark.parametrize("suite", ["reply", "feedback"])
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


@pytest.mark.parametrize("suite", ["reply", "feedback"])
def test_the_offline_baseline_passes_every_gate(suite):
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


def test_check_fails_when_a_gate_is_below_one(capsys):
    def junk(messages, info):
        return ModelResponse(parts=[TextPart("not structured output")])

    with feedback_agent.override(model=FunctionModel(junk)):
        assert main(["feedback", "--check"]) == 1
    out = capsys.readouterr().out
    assert "FAIL: below 1.0:" in out
    assert "RoundCoverage 0.00" in out


def test_the_runner_prints_the_header_and_the_review_count(capsys):
    assert main(["feedback"]) == 0
    out = capsys.readouterr().out
    assert "- AI_MODEL: (unset) → offline" in out
    assert "cases not reviewed yet" in out


def test_tactic_accuracy_is_never_a_gate():
    assert "TacticAccuracy" not in GATED
