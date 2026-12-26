"""A fresh launch always opens on the Overview, whatever the URL carries.

A new browser session must not resume a screen from a previous visit, so the
first run of a new session clears the navigation params (scenario, attempt,
view, new) and only the theme survives. In-session navigation still works:
once launched, the URL is left alone.
"""

import pytest
from conftest import APP, SCENARIO, has_text, run_app
from streamlit.testing.v1 import AppTest


def fresh_app(**query):
    """Run the page as a brand-new session opened on `query`."""
    at = AppTest.from_file(APP, default_timeout=30)
    for key, value in query.items():
        at.query_params[key] = str(value)
    return at.run()


@pytest.mark.parametrize(
    "query",
    [
        {"scenario": SCENARIO["id"]},
        {"scenario": SCENARIO["id"], "view": "tries"},
        {"attempt": 11},
        {"attempt": 11, "view": "chat"},
        {"new": 1},
        {"negotiations": 1},
    ],
)
def test_fresh_launch_with_a_deep_url_opens_the_overview(backend, query):
    at = fresh_app(**query)
    for name in ("scenario", "attempt", "view", "new", "negotiations"):
        assert name not in at.query_params
    assert at.session_state["last_screen"] == "overview"
    assert has_text(at, "What do you want to practise?")


def test_fresh_launch_keeps_the_theme(backend):
    at = fresh_app(scenario=SCENARIO["id"], theme="dark")
    assert at.query_params.get("theme") == "dark"
    assert at.session_state["last_screen"] == "overview"


def test_in_session_navigation_still_works(backend):
    at = run_app(scenario=SCENARIO["id"])
    assert at.session_state["last_screen"] == "room"
    assert at.query_params["scenario"] == str(SCENARIO["id"])
    at.run()
    assert at.session_state["last_screen"] == "room"
