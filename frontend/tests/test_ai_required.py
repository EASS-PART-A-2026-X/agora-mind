"""No negotiation without the AI service: a round or a fork that gets a 503
from the backend wrote nothing. The page adds no round and no try, keeps
the user's text and says why in words (CLAUDE.md, States and errors).

Note 10: the backend no longer answers 502 for a round or a fork — a 502
from /reply falls back to the safe reply and a 502 from /assess rates the
message WEAK, so the round is written. The page still maps a 502 to its
own words if one ever arrives (and /feedback can still answer 502).
"""

import httpx
import pytest
from conftest import attempt, has_text, round_, run_app

import api

ROUND_503 = (
    "The AI counterpart is unavailable, so your message was not sent. "
    "Try again in a minute."
)
ROUND_502 = (
    "The AI counterpart's answer couldn't be used, so your message was not sent. "
    "Send it again."
)
FORK_503 = (
    "The AI counterpart is unavailable, so the new try was not created. "
    "Try again in a minute."
)
FORK_502 = (
    "The AI counterpart's answer couldn't be used, so the new try was not "
    "created. Send it again."
)
TEXT = "Can we talk about 20,000?"


@pytest.fixture
def chat(backend):
    """Try 1 (id 12), ACTIVE, two rounds."""
    backend.attempts = [
        attempt(
            12,
            [
                round_(201, 12, 1, "Hello.", offers=(18000.0, 12.0)),
                round_(202, 12, 2, "More please.", offers=(18380.0, 12.0)),
            ],
        )
    ]
    return backend


# --- api.py ---


@pytest.mark.parametrize(("code", "sentence"), [(503, ROUND_503), (502, ROUND_502)])
def test_send_round_says_the_message_was_not_sent(mock, code, sentence):
    mock.post("/attempts/12/rounds").respond(
        code, json={"detail": "AI service unavailable"}
    )
    with pytest.raises(api.BackendError) as caught:
        api.send_round(12, TEXT)
    assert str(caught.value) == sentence


@pytest.mark.parametrize(("code", "sentence"), [(503, FORK_503), (502, FORK_502)])
def test_fork_says_the_new_try_was_not_created(mock, code, sentence):
    mock.post("/attempts/12/fork").respond(
        code, json={"detail": "AI service returned invalid output"}
    )
    with pytest.raises(api.BackendError) as caught:
        api.fork_attempt(12, 1, TEXT)
    assert str(caught.value) == sentence


def test_a_read_timeout_still_may_have_been_saved(mock):
    mock.post("/attempts/12/fork").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(api.BackendNoAnswer) as caught:
        api.fork_attempt(12, 1, TEXT)
    assert str(caught.value) == api.MESSAGE_MAYBE_SAVED


# --- the page ---


@pytest.mark.parametrize(("code", "sentence"), [(503, ROUND_503), (502, ROUND_502)])
def test_a_failed_round_keeps_the_text_and_adds_no_round(chat, mock, code, sentence):
    mock.post("/attempts/12/rounds").respond(code, json={"detail": "x"})
    at = run_app(attempt=12)
    at.chat_input(key="reply_12").set_value(TEXT).run()
    assert not at.exception
    assert has_text(at, sentence)
    unsent = at.text_area(key="unsent_12")
    assert unsent.label == "Your unsent message"
    assert unsent.value == TEXT
    assert not has_text(at, "ROUND 3")  # no new round on screen
    assert "arriving_reply" not in at.session_state


def test_send_again_after_the_ai_is_back(chat, mock):
    post = mock.post("/attempts/12/rounds")
    post.side_effect = [
        httpx.Response(503, json={"detail": "AI service unavailable"}),
        httpx.Response(201, json=round_(203, 12, 3, TEXT)),
    ]
    at = run_app(attempt=12)
    at.chat_input(key="reply_12").set_value(TEXT).run()
    assert has_text(at, ROUND_503)
    at.button(key="resend_12").click().run()
    assert not at.exception
    assert post.call_count == 2
    assert not has_text(at, ROUND_503)


@pytest.mark.parametrize(("code", "sentence"), [(503, FORK_503), (502, FORK_502)])
def test_a_failed_fork_keeps_the_dialog_and_its_text(chat, mock, code, sentence):
    mock.post("/attempts/12/fork").respond(code, json={"detail": "x"})
    at = run_app(attempt=12)
    at.button(key="branch_201").click().run()
    at.text_area(key="fork_text_201").set_value("A bolder hello.")
    at.button(key="fork_submit_201").click().run()
    assert not at.exception
    assert has_text(at, sentence)
    assert at.text_area(key="fork_text_201").value == "A bolder hello."
    assert at.query_params.get("attempt") == "12"  # no new try opened
    assert "notice" not in at.session_state
