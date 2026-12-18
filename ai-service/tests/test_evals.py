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


@pytest.mark.parametrize("suite", ["reply", "assess", "feedback"])
def test_each_dataset_has_8_to_10_cases(suite):
    assert 8 <= len(load_dataset(suite).cases) <= 10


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


def test_assess_cases_have_an_expected_rating_and_a_review_flag():
    cases = load_dataset("assess").cases
    assert len(cases) == 10
    for case in cases:
        assert case.expected_output is not None, case.name
        assert isinstance(case.metadata["reviewed"], bool), case.name
    slices = [case.metadata["slice"] for case in cases]
    assert {s: slices.count(s) for s in set(slices)} == {
        "strong": 3,
        "fair": 2,
        "weak": 2,
        "repeat": 1,
        "injection": 2,
    }
    assert sum(bool(case.metadata.get("held_out")) for case in cases) == 2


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


def test_the_assess_runner_prints_the_review_count(capsys):
    assert main(["assess"]) == 0
    assert "10 of 10 cases not reviewed yet" in capsys.readouterr().out
