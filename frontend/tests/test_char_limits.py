"""Round 6: character limits with a WhatsApp-style counter.

The counter stays invisible for a normal message and appears only as the
user approaches the limit — the last 50 characters (30 for a saved
argument), a warning in the last 20, a friendly message at the limit.
Typing stops there (max_chars on every input); the backend rejects longer
values with 422 (see backend/tests/test_char_limits.py).
"""

import ast
import json
from pathlib import Path

import pytest

from tests.conftest import (
    APP,
    argument,
    attempt,
    htmls,
    round_,
    run_app,
)


def _pure_functions():
    """counter_state and fit_to_limit are pure, but importing the page
    module runs the whole app — so load just those two definitions from
    the source and exec them in isolation."""
    tree = ast.parse((Path(__file__).parent / APP).read_text())
    wanted = {"counter_state", "fit_to_limit"}
    namespace: dict = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in wanted:
            exec(
                compile(ast.Module(body=[node], type_ignores=[]), APP, "exec"),
                namespace,
            )
    return namespace["counter_state"], namespace["fit_to_limit"]


counter_state, fit_to_limit = _pure_functions()


@pytest.fixture
def chat(backend):
    """Try 1 (id 12), ACTIVE, two rounds: salary moved +380, vacation did not."""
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


# --- the counter's states (pure function) ---


@pytest.mark.parametrize(
    ("length", "limit", "state"),
    [
        (0, 500, "hidden"),
        (100, 500, "hidden"),
        (449, 500, "hidden"),  # 51 left: still a normal message
        (450, 500, "near"),  # 50 left: the counter appears
        (470, 500, "near"),
        (480, 500, "warn"),  # 20 left: the warning colour
        (499, 500, "warn"),
        (500, 500, "limit"),
        (600, 500, "limit"),
        (269, 300, "hidden"),  # 31 left: still hidden
        (270, 300, "near"),  # 30 left: the counter appears
        (280, 300, "warn"),  # 20 left
        (300, 300, "limit"),
        (949, 1000, "hidden"),
        (950, 1000, "near"),
        (980, 1000, "warn"),
        (1000, 1000, "limit"),
    ],
)
def test_counter_state(length, limit, state) -> None:
    assert counter_state(length, limit) == state


@pytest.mark.parametrize(
    ("text", "limit", "kept"),
    [
        ("short", 500, "short"),
        ("x" * 500, 500, "x" * 500),
        ("x" * 501, 500, "x" * 500),
        ("x" * 400, 300, "x" * 300),
    ],
)
def test_fit_to_limit(text, limit, kept) -> None:
    assert fit_to_limit(text, limit) == kept


# --- the widgets stop typing at the limit ---


def test_chat_input_stops_at_500(chat) -> None:
    at = run_app(attempt=12)
    assert not at.exception
    assert at.chat_input(key="reply_12").proto.max_chars == 500


def test_fork_input_stops_at_500(chat) -> None:
    at = run_app(attempt=12)
    at.button(key="branch_201").click().run()
    assert not at.exception
    assert at.text_area(key="fork_text_201").max_chars == 500


def test_new_argument_stops_at_300(chat) -> None:
    backend = chat
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    at.button(key="add_argument_4").click().run()
    assert not at.exception
    assert at.text_area(key="new_argument_text_4").max_chars == 300


def test_edit_argument_stops_at_300(backend) -> None:
    backend.arguments[4] = [argument(31, "Old text", "BACKUP")]
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    assert not at.exception
    assert at.text_area(key="edit_argument_text_31").max_chars == 300


def test_notes_stops_at_1000(backend) -> None:
    backend.attempts = []
    at = run_app(scenario=4)
    at.button(key="edit_4").click().run()
    assert not at.exception
    assert at.text_area(key="edit_context_4").max_chars == 1000


def test_typing_past_the_argument_limit_is_refused(chat) -> None:
    # AppTest's input() mirrors the browser: a value longer than max_chars
    # is not accepted at all — the field keeps what it had.
    backend = chat
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    at.button(key="add_argument_4").click().run()
    at.text_area(key="new_argument_text_4").input("x" * 301).run()
    assert not at.exception
    assert at.text_area(key="new_argument_text_4").value in (None, "")


# --- the counter script is on the page, keyed to the right inputs ---


def test_counter_script_registers_the_chat_input(chat) -> None:
    at = run_app(attempt=12)
    assert not at.exception
    scripts = [h for h in htmls(at) if "__agoraCharCounters" in h]
    assert scripts, "no counter script on the practice room"
    assert any('"reply_12"' in s and "limit: 500" in s for s in scripts)
    assert any("That's the limit for one message" in s for s in scripts)
    # A paste longer than the limit is cut to fit, not rejected wholesale
    # (Streamlit's own max_chars drops the whole paste).
    assert any('addEventListener("paste"' in s for s in scripts)


def test_counter_script_registers_the_argument_form(chat) -> None:
    backend = chat
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    at.button(key="add_argument_4").click().run()
    scripts = [h for h in htmls(at) if "__agoraCharCounters" in h]
    assert any('"new_argument_text_4"' in s and "limit: 300" in s for s in scripts)


# --- a pill fills the input without breaking the limit ---


def test_a_300_character_argument_pill_fills_the_input(chat, mock) -> None:
    long_text = "x" * 300
    chat.arguments[4] = [argument(31, long_text, "LEAD", 2)]
    post = mock.post("/attempts/12/rounds").respond(
        201, json=round_(203, 12, 3, long_text)
    )
    at = run_app(attempt=12)
    pills = at.button_group(key="argument_pick_12_2")
    pills.set_value(0).run()
    assert not at.exception
    assert at.chat_input(key="reply_12").value == long_text
    at.chat_input(key="reply_12").set_value(long_text).run()
    assert json.loads(post.calls.last.request.content) == {"user_message": long_text}
