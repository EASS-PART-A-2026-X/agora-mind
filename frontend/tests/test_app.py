"""The page in-process (AppTest) against a faked backend (respx).

Names, keys and sentences come from the UI contract in CLAUDE.md.
"""

import json
import re

import httpx
import pytest
import respx
from streamlit.testing.v1 import AppTest

from api import BACKEND_URL as BASE  # the URL api.py really calls

APP = "../streamlit_app.py"  # resolved relative to THIS test file

DILEMMA = {
    "id": 7,
    "title": "Lying",
    "prompt": "Is it ever right?",
    "category": "ethics",
}
OTHER = {"id": 8, "title": "Free will", "prompt": "Are we free?", "category": "mind"}
SESSION = {
    "id": 3,
    "dilemma_id": 7,
    "thesis": "Never lie.",
    "state": "TURN_1",
    "created_at": "2026-11-13T10:00:00Z",
}


def shown(text: str) -> str:
    """The text as the browser renders it: Markdown escapes removed."""
    return re.sub(r"\\(.)", r"\1", text)


def texts(elements) -> list[str]:
    return [shown(e.value) for e in elements]


def by_label(elements, label: str):
    """Find a widget by label (the start-session keys carry a version)."""
    [widget] = [w for w in elements if w.label == label]
    return widget


@pytest.fixture
def backend():
    with respx.mock(base_url=BASE, assert_all_called=False) as mock:
        yield mock


def start_app(backend, dilemmas=None, sessions=None) -> AppTest:
    backend.get("/dilemmas").respond(
        200, json=[DILEMMA] if dilemmas is None else dilemmas
    )
    backend.get("/sessions").respond(200, json=[] if sessions is None else sessions)
    # A cold first run can take longer than the 3 s default.
    return AppTest.from_file(APP, default_timeout=30).run()


# a
def test_list_shows_each_dilemma(backend) -> None:
    at = start_app(backend, dilemmas=[DILEMMA, OTHER])
    assert not at.exception
    labels = [shown(e.label) for e in at.expander]
    assert "Lying · ethics" in labels
    assert "Free will · mind" in labels


# b
def test_empty_states(backend) -> None:
    at = start_app(backend, dilemmas=[], sessions=[])
    assert not at.exception
    infos = texts(at.info)
    assert "No dilemmas yet. Add one in the 'Add a dilemma' tab." in infos
    assert "No sessions yet. Start one in the 'Start a session' tab." in infos


# c
def test_backend_down(backend) -> None:
    backend.get("/dilemmas").mock(side_effect=httpx.ConnectError("refused"))
    backend.get("/sessions").mock(side_effect=httpx.ConnectError("refused"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any(
        t.startswith(f"Cannot reach the backend at {BASE}.") for t in texts(at.error)
    )
    assert at.button(key="refresh").label == "Refresh"
    assert len(at.tabs) == 0


# d
def test_list_answers_500(backend) -> None:
    backend.get("/dilemmas").respond(500)
    backend.get("/sessions").respond(200, json=[])
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert "The backend failed (500). Check its logs." in texts(at.error)


def fill_add_form(at: AppTest) -> None:
    at.text_input(key="add-dilemma-title").set_value("  Trolley  ")
    at.text_area(key="add-dilemma-prompt").set_value("Pull the lever?")
    at.text_input(key="add-dilemma-category").set_value("ethics")


# e
def test_add_422_is_shown_per_field(backend) -> None:
    backend.post("/dilemmas").respond(
        422,
        json={
            "detail": [
                {
                    "loc": ["body", "title"],
                    "msg": "String should have at most 120 characters",
                    "type": "string_too_long",
                }
            ]
        },
    )
    at = start_app(backend)
    fill_add_form(at)
    at.button(key="add-dilemma-submit").click().run()
    assert not at.exception
    assert any(t.startswith("Please fix: title: ") for t in texts(at.error))


# f
def test_add_lost_reply_says_change_may_be_saved(backend) -> None:
    backend.post("/dilemmas").mock(side_effect=httpx.ReadTimeout("no reply"))
    at = start_app(backend)
    fill_add_form(at)
    at.button(key="add-dilemma-submit").click().run()
    assert not at.exception
    assert (
        "The backend did not answer in time. Your change may have been saved. "
        "Press Refresh and check before trying again." in texts(at.error)
    )


# g
def test_add_sends_exactly_the_contract_fields(backend) -> None:
    post = backend.post("/dilemmas").respond(
        201, json={"id": 9, "title": "Trolley", "prompt": "Pull?", "category": "ethics"}
    )
    at = start_app(backend)
    fill_add_form(at)
    at.button(key="add-dilemma-submit").click().run()
    assert not at.exception
    assert json.loads(post.calls.last.request.content) == {
        "title": "  Trolley  ",
        "prompt": "Pull the lever?",
        "category": "ethics",
    }
    assert "Added Trolley." in texts(at.success)


# h
def test_edit_and_delete_dilemma(backend) -> None:
    patch = backend.patch("/dilemmas/7").respond(
        200, json={**DILEMMA, "title": "Lying, again"}
    )
    delete = backend.delete("/dilemmas/7").respond(204)
    at = start_app(backend)

    at.text_input(key="dilemma-7-title").set_value("Lying, again")
    at.button(key="dilemma-7-save").click().run()
    assert not at.exception
    assert json.loads(patch.calls.last.request.content) == {
        "title": "Lying, again",
        "prompt": "Is it ever right?",
        "category": "ethics",
    }
    assert "Saved Lying, again." in texts(at.success)

    at.button(key="dilemma-7-delete").click().run()
    assert not at.exception
    assert delete.call_count == 1
    assert delete.calls.last.request.content == b""
    assert any(t.startswith("Deleted ") for t in texts(at.success))


# i
def test_delete_dilemma_with_sessions_409(backend) -> None:
    backend.delete("/dilemmas/7").respond(
        409, json={"detail": "Dilemma 7 has sessions; delete them first"}
    )
    at = start_app(backend, sessions=[SESSION])
    at.button(key="dilemma-7-delete").click().run()
    assert not at.exception
    assert (
        "This dilemma still has sessions. Delete them in the Sessions tab first."
        in texts(at.error)
    )


# j
def test_start_session_sends_exactly_dilemma_id_and_thesis(backend) -> None:
    post = backend.post("/sessions").respond(201, json={**SESSION, "id": 11})
    at = start_app(backend, dilemmas=[DILEMMA, OTHER])
    by_label(at.selectbox, "Dilemma").set_value(8)
    by_label(at.text_area, "Your thesis").set_value("We are free.")
    at.button(key="start-session-submit").click().run()
    assert not at.exception
    assert json.loads(post.calls.last.request.content) == {
        "dilemma_id": 8,
        "thesis": "We are free.",
    }
    assert "Started session 11." in texts(at.success)


# k
def test_next_turn_sends_only_the_next_state(backend) -> None:
    patch = backend.patch("/sessions/3").respond(
        200, json={**SESSION, "state": "TURN_2"}
    )
    at = start_app(backend, sessions=[SESSION])
    at.button(key="session-3-next").click().run()
    assert not at.exception
    assert json.loads(patch.calls.last.request.content) == {"state": "TURN_2"}
    assert "Session 3: Turn 2 of 3." in texts(at.success)


# l
def test_next_turn_409_says_session_moved_on(backend) -> None:
    backend.patch("/sessions/3").respond(
        409,
        json={
            "detail": "Cannot move session 3 from TURN_2 to TURN_2; "
            "the only allowed next state is TURN_3"
        },
    )
    at = start_app(backend, sessions=[SESSION])
    at.button(key="session-3-next").click().run()
    assert not at.exception
    assert (
        "This session has already moved on or is completed. "
        "Press Refresh to see where it stands." in texts(at.error)
    )


# m
def test_start_thesis_survives_a_stopped_backend(backend) -> None:
    at = start_app(backend)
    by_label(at.text_area, "Your thesis").set_value("My draft")

    down = httpx.ConnectError("refused")
    backend.get("/dilemmas").mock(side_effect=down)
    backend.get("/sessions").mock(side_effect=down)
    post = backend.post("/sessions").mock(side_effect=down)
    at.button(key="start-session-submit").click().run()
    assert not at.exception
    assert len(at.tabs) == 0  # the page stopped; the form was not drawn
    assert post.call_count == 0

    backend.get("/dilemmas").respond(200, json=[DILEMMA])
    backend.get("/sessions").respond(200, json=[])
    at.button(key="refresh").click().run()
    assert not at.exception
    assert by_label(at.text_area, "Your thesis").value == "My draft"
