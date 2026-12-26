"""The "Coach feedback" card on the Outcome screen (UI contract, 5) Outcome)."""

import httpx
import pytest
from conftest import (
    CREATED,
    SALARY,
    VACATION,
    attempt,
    has_text,
    outcome_row,
    round_,
    run_app,
    shown,
    texts,
)

import api

FEEDBACK_TIMEOUT = {"connect": 2.0, "read": 100.0, "write": 100.0, "pool": 100.0}


def closed_try(backend, rounds: int = 2, status: str = "DEAL") -> None:
    """Try 1 (id 11), closed after `rounds` rounds."""
    rows = [round_(500 + n, 11, n, f"Message {n}") for n in range(1, rounds + 1)]
    backend.attempts = [attempt(11, rows, status=status)]
    backend.outcomes[11] = [
        outcome_row(SALARY, 19200.0, 19940.0, "LEFT_ON_TABLE"),
        outcome_row(VACATION, 16.0, 16.0, "MAXED_OUT"),
    ]


def feedback(**changes) -> dict:
    data = {
        "attempt_id": 11,
        "rounds": [
            {"number": 1, "tactic": "QUESTION", "note": "You asked *first*."},
            {"number": 2, "tactic": "ANCHOR", "note": "You named 19,200."},
        ],
        "strengths": ["You asked before you anchored."],
        "missed": ["Give a reason for your number."],
        "next_try": "Hold your position a round longer.",
        "model": "offline",
        "created_at": CREATED,
    }
    return data | changes


def button_keys(at) -> set[str]:
    return {b.key for b in at.button}


# --- what the card shows ---


def test_no_feedback_yet_offers_the_button(backend):
    closed_try(backend)
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, "Coach feedback")
    assert has_text(at, "Get a round-by-round review of this try.")
    assert at.button(key="feedback_get_11").label == "Get feedback"
    assert "feedback_redo_11" not in button_keys(at)


def test_feedback_is_shown_round_by_round(backend):
    closed_try(backend)
    backend.feedback[11] = feedback()
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, "Round 1 · Asked a question")
    assert has_text(at, "Round 2 · Named a number")
    # Backend text goes through plain(): the stars stay stars, not italics.
    assert "You asked *first*." in [shown(t) for t in texts(at)]
    for heading in ("What worked", "What you could try", "Next time"):
        assert has_text(at, heading)
    assert has_text(at, "You asked before you anchored.")
    assert has_text(at, "Hold your position a round longer.")
    assert at.button(key="feedback_redo_11").label == "Write it again"
    assert "feedback_get_11" not in button_keys(at)


def test_debrief_pairs_advice_with_the_actual_message(backend):
    closed_try(backend)
    row = outcome_row(VACATION, 3.5, 3.5, "MAXED_OUT")
    backend.outcomes[11] = [row | {"walk_away_value": 5, "above_floor": False}]
    backend.feedback[11] = feedback()
    at = run_app(attempt=11)
    assert not at.exception
    # The outcome table still shows the agreed value and the walk-away
    # point, but the "What to take into your next conversation" card that
    # used to spell out the boundary is gone (round 2, note 18).
    assert has_text(at, "Your walk-away point")
    assert has_text(at, "3.5 days")
    assert not has_text(at, "What to take into your next conversation")
    assert not has_text(at, "REVEALED")
    assert has_text(at, "You wrote “Message 2”")


@pytest.mark.parametrize(
    ("tactic", "words"),
    [
        ("ANCHOR", "Named a number"),
        ("JUSTIFY", "Gave a reason"),
        ("QUESTION", "Asked a question"),
        ("TRADE", "Offered a trade"),
        ("CONCEDE", "Moved toward them"),
        ("ALTERNATIVE", "Mentioned another option"),
        ("ACCEPT", "Accepted"),
        ("OTHER", "Other"),
    ],
)
def test_tactic_words(backend, tactic, words):
    closed_try(backend, rounds=1)
    backend.feedback[11] = feedback(
        rounds=[{"number": 1, "tactic": tactic, "note": "A note."}]
    )
    at = run_app(attempt=11)
    assert has_text(at, f"Round 1 · {words}")


def test_no_missed_hides_that_heading(backend):
    closed_try(backend)
    backend.feedback[11] = feedback(missed=[])
    at = run_app(attempt=11)
    assert not has_text(at, "What you could try")


def test_zero_rounds_has_nothing_to_review_and_no_button(backend):
    closed_try(backend, rounds=0, status="NO_DEAL")
    backend.outcomes[11] = [
        outcome_row(SALARY, None, 19940.0, "NO_DEAL"),
        outcome_row(VACATION, None, 16.0, "NO_DEAL"),
    ]
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, "There are no rounds to review.")
    assert "feedback_get_11" not in button_keys(at)
    assert backend.get_feedback.calls.call_count == 0


# --- pressing the button ---


def test_get_feedback_posts_no_body_and_shows_it(backend, mock):
    closed_try(backend)

    def store(request):
        backend.feedback[11] = feedback()
        return httpx.Response(201, json=feedback())

    post = mock.post("/attempts/11/feedback").mock(side_effect=store)
    at = run_app(attempt=11)
    at.button(key="feedback_get_11").click().run()
    assert not at.exception
    assert post.calls.call_count == 1
    assert post.calls.last.request.content == b""
    assert has_text(at, "Round 1 · Asked a question")


def test_write_it_again_posts_again(backend, mock):
    closed_try(backend)
    backend.feedback[11] = feedback()

    def store(request):
        backend.feedback[11] = feedback(next_try="A fresh suggestion.")
        return httpx.Response(201, json=backend.feedback[11])

    post = mock.post("/attempts/11/feedback").mock(side_effect=store)
    at = run_app(attempt=11)
    at.button(key="feedback_redo_11").click().run()
    assert not at.exception
    assert post.calls.call_count == 1
    assert has_text(at, "A fresh suggestion.")


@pytest.mark.parametrize(
    ("status_code", "detail", "message"),
    [
        (
            503,
            "AI service unavailable",
            "AI service is unavailable, try again in a minute.",
        ),
        (
            502,
            "AI service returned invalid output",
            "The coach's answer couldn't be used. Press Get feedback to try again.",
        ),
        (
            409,
            "Attempt 11 has no rounds to review",
            "Attempt 11 has no rounds to review.",
        ),
    ],
)
def test_errors_are_said_in_words(backend, mock, status_code, detail, message):
    closed_try(backend)
    mock.post("/attempts/11/feedback").respond(status_code, json={"detail": detail})
    at = run_app(attempt=11)
    at.button(key="feedback_get_11").click().run()
    assert not at.exception
    assert [shown(e.value) for e in at.error] == [message]
    # Nothing changed: the button is still there for another try.
    assert at.button(key="feedback_get_11").label == "Get feedback"


def test_a_lost_reply_says_it_may_have_been_saved(backend, mock):
    closed_try(backend)
    mock.post("/attempts/11/feedback").mock(side_effect=httpx.ReadTimeout("slow"))
    at = run_app(attempt=11)
    at.button(key="feedback_get_11").click().run()
    assert [shown(e.value) for e in at.error] == [api.CHANGE_MAYBE_SAVED]


# --- api.py ---


def test_request_feedback_waits_100_seconds(mock):
    route = mock.post("/attempts/11/feedback").respond(201, json=feedback())
    assert api.request_feedback(11) == feedback()
    assert route.calls.last.request.extensions["timeout"] == FEEDBACK_TIMEOUT


def test_get_feedback_is_none_when_there_is_none(mock):
    detail = "There is no feedback for attempt 11 yet"
    mock.get("/attempts/11/feedback").respond(404, json={"detail": detail})
    assert api.get_feedback(11) is None


def test_get_feedback_uses_the_normal_timeout(mock):
    route = mock.get("/attempts/11/feedback").respond(200, json=feedback())
    assert api.get_feedback(11) == feedback()
    assert route.calls.last.request.extensions["timeout"]["read"] == 10.0


# --- which rounds moved them (earned concessions) ---


def assessed_try(backend, moved: list[bool], assessment: str = "assessed") -> None:
    """Try 1 (id 11), closed. Round 1 is "none"; round n >= 2 has `assessment`
    and is marked moved when moved[n - 2]."""
    rows = [round_(501, 11, 1, "Message 1") | {"assessment": "none"}] + [
        round_(500 + n, 11, n, f"Message {n}")
        | {
            "assessment": assessment,
            "argument_strength": (
                None if assessment != "assessed" else "STRONG" if m else "WEAK"
            ),
            "argument_moved": m,
        }
        for n, m in enumerate(moved, start=2)
    ]
    backend.attempts = [attempt(11, rows, status="DEAL")]
    backend.outcomes[11] = [
        outcome_row(SALARY, 19200.0, 19940.0, "LEFT_ON_TABLE"),
        outcome_row(VACATION, 16.0, 16.0, "MAXED_OUT"),
    ]


@pytest.mark.parametrize(
    ("moved", "caption"),
    [
        ([False, False, False], "None of your arguments moved them this time."),
        ([True, False], "Your arguments moved them in 1 of 2 rounds."),
        ([True, True, True], "Your arguments moved them in 3 of 3 rounds."),
        ([True], "Your arguments moved them in 1 of 1 rounds."),
    ],
)
def test_the_moved_caption(backend, moved, caption):
    assessed_try(backend, moved)
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, caption)


def test_the_caption_counts_only_assessed_rounds(backend):
    """M counts the "assessed" rounds: skipped, unavailable and invalid rounds
    are not part of it."""
    assessed_try(backend, [True, False])
    rows = backend.attempts[0]["rounds"]
    rows += [
        round_(500 + n, 11, n, f"Message {n}") | {"assessment": kind}
        for n, kind in ((4, "unavailable"), (5, "invalid"), (6, "skipped"))
    ]
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, "Your arguments moved them in 1 of 2 rounds.")


@pytest.mark.parametrize("assessment", ["unavailable", "invalid", "skipped"])
def test_no_moved_caption_when_no_round_was_assessed(backend, assessment):
    assessed_try(backend, [False, False], assessment=assessment)
    at = run_app(attempt=11)
    assert not at.exception
    assert not has_text(at, "moved them")


def test_no_moved_caption_with_one_round(backend):
    assessed_try(backend, [])
    at = run_app(attempt=11)
    assert not at.exception
    assert not has_text(at, "moved them")


def test_a_moved_round_is_marked_in_the_feedback(backend):
    assessed_try(backend, [True])
    backend.feedback[11] = feedback()
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, "Round 1 · Asked a question")
    assert not has_text(at, "Round 1 · Asked a question · Moved them")
    assert has_text(at, "Round 2 · Named a number · Moved them")


def test_an_unmoved_round_has_no_marker(backend):
    assessed_try(backend, [False])
    backend.feedback[11] = feedback()
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, "Round 2 · Named a number")
    assert not has_text(at, "Moved them")


def test_rounds_without_the_new_fields_still_work(backend):
    """An older backend sends no assessment, argument_strength or argument_moved:
    nothing was assessed, so there is no caption and no marker."""
    closed_try(backend, rounds=3)
    backend.feedback[11] = feedback(
        rounds=[
            {"number": n, "tactic": "QUESTION", "note": "A note."} for n in (1, 2, 3)
        ]
    )
    at = run_app(attempt=11)
    assert not at.exception
    assert not has_text(at, "moved them")
    assert not has_text(at, "Moved them")


def test_api_reads_the_new_fields_with_defaults():
    old = round_(1, 11, 2, "Hi")
    assert api.assessment(old) is None
    assert api.argument_moved(old) is False
    assert api.argument_strength(old) is None
    new = old | {
        "assessment": "assessed",
        "argument_strength": "FAIR",
        "argument_moved": True,
    }
    assert api.assessment(new) == "assessed"
    assert api.argument_moved(new) is True
    assert api.argument_strength(new) == "FAIR"
    rounds = [
        round_(1, 11, 1, "x") | {"assessment": "none"},
        round_(2, 11, 2, "x") | {"assessment": "assessed", "argument_moved": True},
        round_(3, 11, 3, "x") | {"assessment": "assessed"},
        round_(4, 11, 4, "x") | {"assessment": "unavailable"},
    ]
    assert api.moved_count(attempt(11, rounds, status="DEAL")) == (1, 2)


def test_rounds_and_forks_wait_40_seconds():
    assert api.ROUND_TIMEOUT == httpx.Timeout(40.0, connect=2.0)
