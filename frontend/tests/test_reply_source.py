"""EX3: who wrote the counterpart's reply, the room's other side, and the
longer timeout for a round or a fork (CLAUDE.md, "Timeouts")."""

import httpx
import pytest
from conftest import SCENARIO, attempt, has_text, round_, run_app

import api

SCRIPTED = "The AI counterpart is offline, so this reply is scripted."
AI_PLAYS = "The AI counterpart plays them this way."
ROUND_TIMEOUT = {"connect": 2.0, "read": 40.0, "write": 40.0, "pool": 40.0}


def with_source(rnd: dict, source: str | None) -> dict:
    if source is None:
        return rnd  # a round from a backend before reply_source
    return {**rnd, "reply_source": source}


@pytest.mark.parametrize(
    ("source", "shown"), [("scripted", True), ("ai", False), (None, False)]
)
def test_the_scripted_caption_only_for_scripted_replies(backend, source, shown):
    backend.attempts = [
        attempt(12, [with_source(round_(201, 12, 1, "Hello."), source)])
    ]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, "Reply 1.")
    assert has_text(at, SCRIPTED) is shown


def test_each_round_has_its_own_caption(backend):
    backend.attempts = [
        attempt(
            12,
            [
                with_source(round_(201, 12, 1, "Hello."), "ai"),
                with_source(round_(202, 12, 2, "More."), "scripted"),
                with_source(round_(203, 12, 3, "Please."), "scripted"),
            ],
        )
    ]
    at = run_app(attempt=12)
    assert not at.exception
    assert sum(SCRIPTED in c.value for c in at.caption) == 2


def test_the_read_only_conversation_shows_it_too(backend):
    backend.attempts = [
        attempt(
            12,
            [with_source(round_(201, 12, 1, "Hello."), "scripted")],
            status="NO_DEAL",
        )
    ]
    backend.outcomes[12] = []
    at = run_app(attempt=12, view="chat")
    assert not at.exception
    assert has_text(at, SCRIPTED)


def test_the_room_shows_no_other_side(backend):
    # "The other side" panel is removed: the room never shows the
    # counterpart's role, traits or how the AI plays them.
    at = run_app(scenario=4)
    assert not at.exception
    assert not has_text(at, "Team lead")
    assert not has_text(at, ":gray-badge[Budget-minded]")
    assert not has_text(at, AI_PLAYS)
    assert not has_text(at, "The other side")


def test_no_role_and_no_traits_show_no_other_side_either(backend):
    backend.scenarios = [{**SCENARIO, "counterpart_role": "", "counterpart_traits": []}]
    at = run_app(scenario=4)
    assert not at.exception
    assert not has_text(at, "Team lead")
    assert not has_text(at, AI_PLAYS)
    assert not has_text(at, "The other side")


# --- api.py: a round and a fork wait 40 s, everything else 10 s ---


def test_send_round_waits_40_seconds(mock):
    route = mock.post("/attempts/12/rounds").respond(201, json=round_(201, 12, 1, "Hi"))
    api.send_round(12, "Hi")
    assert route.calls.last.request.extensions["timeout"] == ROUND_TIMEOUT


def test_fork_waits_40_seconds(mock):
    route = mock.post("/attempts/12/fork").respond(201, json=attempt(15, []))
    api.fork_attempt(12, 1, "Hi")
    assert route.calls.last.request.extensions["timeout"] == ROUND_TIMEOUT


def test_a_round_that_times_out_may_have_been_saved(mock):
    mock.post("/attempts/12/rounds").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(api.BackendNoAnswer) as caught:
        api.send_round(12, "Hi")
    assert str(caught.value) == api.MESSAGE_MAYBE_SAVED
