"""The fictional example must leave the user's saved work alone."""

import pytest
from conftest import has_text, run_app


@pytest.mark.parametrize("goal", ["salary", "leave", "both"])
def test_tour_replies_review_and_branch_are_local(backend, mock, goal):
    at = run_app()
    before = len(mock.calls)
    at.button(key="home_demo").click().run()
    assert not at.exception
    assert at.button(key="tour_next").disabled
    at.button(key=f"guide_{goal}").click().run()
    at.button(key="tour_next").click().run()
    assert at.button(key="tour_review").disabled
    at.button(key="guide_A").click().run()
    assert has_text(at, "You kept the focus on salary.")
    at.button(key="tour_review").click().run()
    assert has_text(at, "The salary stayed fixed.")
    at.button(key="tour_retry").click().run()
    assert has_text(at, "You opened a second topic")
    at.button(key="tour_review").click().run()
    assert has_text(at, "reviewed." if goal == "salary" else "specific number of days.")
    assert len(mock.calls) == before
    at.button(key="exit_guide").click().run()
    assert not at.exception
    assert "walkthrough" not in at.session_state
    assert all(call.request.method == "GET" for call in mock.calls)


def test_demo_exit_preserves_a_saved_setup(backend, mock):
    backend.draft = {
        "answers": {"title": "My terms", "items": []},
        "log": [{"role": "you", "text": "My terms"}],
        "history": [],
        "step": "counterpart",
    }
    at = run_app()
    at.button(key="home_demo").click().run()
    at.button(key="guide_salary").click().run()
    at.button(key="exit_guide").click().run()
    assert at.button(key="nav_draft").label.startswith("Draft: My terms")
    assert all(call.request.method == "GET" for call in mock.calls)
    at.button(key="home_demo").click().run()
    assert at.button(key="tour_next").disabled


def test_classroom_demo_has_one_theme_even_on_old_links(backend, monkeypatch):
    import api

    monkeypatch.setattr(api, "DEMO_MODE", True)
    at = run_app(theme="dark")
    assert not at.exception
    assert "appearance_theme" not in [widget.key for widget in at.get("pills")]
    assert not any("mark-dark.svg" in element.proto.body for element in at.get("html"))
    at.button(key="open_room_4").click().run()
    assert "theme" not in at.query_params
    assert has_text(at, "The negotiation room")
