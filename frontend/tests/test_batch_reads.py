"""The UI uses one page of summaries or results and supports older backends."""

from conftest import (
    SALARY,
    SCENARIO,
    attempt,
    has_text,
    outcome_row,
    run_app,
    summary,
)

import api


def test_resume_without_fetching_transcripts(backend):
    backend.scenarios = [
        {**SCENARIO, "latest_active_attempt_id": 30, "summary": summary(tries=1)},
        {**SCENARIO, "id": 2, "latest_active_attempt_id": None, "summary": summary()},
    ]
    page = run_app()
    assert not page.exception
    # The overview's data still comes from the one batched read, with no
    # per-scenario summary or attempt fetches. (The resume entry itself
    # moved under My negotiations in round 4, which loads each scenario's
    # tries for its status lines.)
    assert has_text(page, "What do you want to practise?")
    assert (
        backend.list_scenarios.calls.last.request.url.params["include_summary"]
        == "true"
    )
    assert not backend.get_summary.called
    assert not backend.list_attempts.called


def test_collect_every_summary_page_and_latest_link(backend):
    backend.scenarios = [
        {**SCENARIO, "id": n, "summary": summary(), "latest_active_attempt_id": n}
        for n in range(1, 102)
    ]
    scenarios, summaries = api.overview_data()
    assert len(summaries) == 101
    assert api.latest_active_attempt(scenarios) == {"id": 101, "scenario_id": 101}
    assert backend.list_scenarios.call_count == 2
    assert not backend.get_summary.called
    assert not backend.list_attempts.called


def test_older_backend_uses_individual_reads(backend):
    backend.attempts = [attempt(12, [])]
    scenarios, summaries = api.overview_data()
    assert summaries[4] == summary()
    assert api.latest_active_attempt(scenarios) == {"id": 12, "scenario_id": 4}
    assert backend.get_summary.call_count == 1
    assert backend.list_attempts.call_count == 1


def test_only_closed_history_uses_embedded_results(backend):
    result = outcome_row(SALARY, 19000.0, 19600.0, "LEFT_ON_TABLE")
    for key in (
        "hidden_limit",
        "target_was_reachable",
        "direction",
        "target_value",
        "start_value",
        "walk_away_value",
    ):
        result.pop(key)
    backend.attempts = [
        {**attempt(11, [], status="DEAL"), "results": [result]},
        attempt(12, []),
    ]
    page = run_app(scenario=4, view="tries")
    assert not page.exception
    assert has_text(page, "Monthly salary 19,000")
    assert (
        backend.list_attempts.calls.last.request.url.params["include_results"] == "true"
    )
    assert not backend.get_outcome.called
    assert api.history_results(backend.attempts[1]) == []


def test_shared_workspace_warning_only_on_demo(backend, monkeypatch):
    monkeypatch.setattr(api, "DEMO_MODE", False)
    assert not has_text(run_app(), "Shared demo")
    monkeypatch.setattr(api, "DEMO_MODE", True)
    assert has_text(run_app(), "Everyone with access sees the same workspace.")
