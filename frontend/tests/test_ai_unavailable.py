"""Live practice paused: when the AI counterpart is unavailable the page
says so plainly, disables starting a try, sending a round, forking and
asking for feedback — and the read-only flows (history, outcome, existing
feedback, closing a try) keep working."""

import httpx
import pytest
from conftest import (
    SALARY,
    VACATION,
    attempt,
    has_text,
    outcome_row,
    round_,
    run_app,
    texts,
)

import api

NOTICE = "Something went wrong, so live practice is paused for now"
UNAVAILABLE = {
    "status": "ok",
    "ai_service": {"available": False, "model": None, "reason": "not_configured"},
}
AVAILABLE = {
    "status": "ok",
    "ai_service": {"available": True, "model": "ollama:x", "reason": "ok"},
}


def report_unavailable(backend) -> None:
    """A later /health route wins in respx, so this overrides the fake
    backend's healthy one."""
    backend.mock.get("/health").respond(200, json=UNAVAILABLE)


def closed_try(backend) -> None:
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")], status="DEAL")]
    backend.outcomes[12] = [
        outcome_row(SALARY, 19200.0, 19940.0, "LEFT_ON_TABLE"),
        outcome_row(VACATION, 16.0, 16.0, "MAXED_OUT"),
    ]


# --- the notice and the disabled starts ---


def test_the_room_shows_the_notice_and_disables_starting(backend):
    report_unavailable(backend)
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(scenario=4)
    assert not at.exception
    assert has_text(at, NOTICE)
    assert has_text(
        at,
        "you can still look at your negotiations, past tries and saved feedback.",
    )
    # The notice is written for the user, not the operator: no technical
    # words (no docker, no compose) in it or anywhere else user-facing.
    assert "docker" not in api.AI_UNAVAILABLE_NOTICE.lower()
    assert "compose" not in api.AI_UNAVAILABLE_NOTICE.lower()
    assert not any(
        word in t.lower() for t in texts(at) for word in ("docker", "compose")
    )
    assert at.button(key="start_4").disabled
    assert at.button(key="continue_4").disabled
    # Reading still works: the room, its numbers and the history link.
    assert has_text(at, "Your tries")
    assert at.button(key="all_tries_4")


def test_the_notice_shows_on_the_overview_too(backend):
    report_unavailable(backend)
    at = run_app()
    assert not at.exception
    assert has_text(at, NOTICE)


def test_an_available_model_shows_no_notice_and_enables_starting(backend):
    backend.mock.get("/health").respond(200, json=AVAILABLE)
    at = run_app(scenario=4)
    assert not at.exception
    assert not has_text(at, NOTICE)
    assert not at.button(key="start_4").disabled


# --- the practice chat: sending and forking off, closing on ---


def test_practice_input_pills_branch_and_resend_are_disabled(backend):
    report_unavailable(backend)
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, NOTICE)
    assert at.chat_input(key="reply_12").disabled
    assert at.pills(key="tactic_12_1").disabled
    assert at.button(key="branch_201").disabled
    assert has_text(at, "Reply 1.")  # the conversation is still there to read
    assert not at.button(key="walk_12").disabled  # closing a try needs no AI


# --- the outcome: feedback off, existing feedback and outcome on ---


def test_feedback_buttons_are_disabled_but_existing_feedback_reads(backend):
    report_unavailable(backend)
    closed_try(backend)
    backend.feedback[12] = {
        "attempt_id": 12,
        "rounds": [{"number": 1, "tactic": "QUESTION", "note": "You asked."}],
        "strengths": ["You asked first."],
        "missed": [],
        "next_try": "Hold your position a round longer.",
        "model": "test-model",
        "created_at": "2026-11-20T10:00:00Z",
    }
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, NOTICE)
    assert at.button(key="feedback_redo_12").disabled
    assert has_text(at, "You asked first.")  # the saved feedback is still here


def test_get_feedback_is_disabled_when_there_is_none_yet(backend):
    report_unavailable(backend)
    closed_try(backend)
    at = run_app(attempt=12)
    assert not at.exception
    assert at.button(key="feedback_get_12").disabled
    assert has_text(at, "Monthly salary")  # the outcome is still there to read


# --- api.health and ai_available ---


def test_health_returns_the_body(mock):
    mock.get("/health").respond(200, json=AVAILABLE)
    assert api.health() == AVAILABLE


def test_backend_down_still_raises_from_health(mock):
    mock.get("/health").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(api.BackendUnavailable):
        api.health()


@pytest.mark.parametrize(
    ("health", "expected"),
    [
        (None, True),
        ({}, True),
        ({"status": "ok"}, True),  # a backend before the ai_service field
        ({"ai_service": {"available": True, "model": "x"}}, True),
        ({"ai_service": {"available": False, "reason": "not_configured"}}, False),
        ({"ai_service": {"available": False, "reason": "unreachable"}}, False),
        ({"ai_service": {"available": False, "reason": "model_not_configured"}}, False),
    ],
)
def test_ai_available(health, expected):
    assert api.ai_available(health) is expected
