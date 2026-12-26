"""The REDO round's new tests (DESIGN_PLAN.md): no green status bar, the
top-bar tabs and logo from every screen, three examples plus "+" in the
set-up, and the How-it-works video.
"""

from pathlib import Path

import pytest
from conftest import (
    attempt,
    has_text,
    htmls,
    round_,
    run_app,
)

import api

APP = Path(__file__).parent.parent / "streamlit_app.py"


def test_no_green_status_bar_anywhere() -> None:
    """Notes 1+7: no `st.success` remains in the page — and no notice banner
    is rendered at all (round 2, note 12): a write's notice is dropped,
    never shown as a bar."""
    source = APP.read_text()
    assert "st.success" not in source
    assert 'key="notice"' not in source


def test_no_notice_banner_after_a_write(backend) -> None:
    """Round 2, note 12: a write shows no status bar at all — discarding a
    set-up lands on the Overview with no banner text."""
    at = run_app(new=1)
    at.chat_input(key="setup_input").set_value("Rent renewal").run()
    assert not at.exception
    at.button(key="setup_discard").click().run()
    at.button(key="setup_discard_yes").click().run()
    assert not at.exception
    assert not has_text(at, "Set-up discarded.")
    assert has_text(at, "What do you want to practise?")


@pytest.mark.parametrize(
    "query",
    [{}, {"negotiations": 1}, {"scenario": 4}, {"attempt": 12}],
)
def test_how_it_works_tab_works_from_every_screen(backend, query) -> None:
    """Note 12: "How it works" opens from every screen."""
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(**query)
    at.button(key="nav_how").click().run()
    assert not at.exception
    assert at.query_params["how"] == "1"
    assert has_text(at, "How it works")


def test_how_it_works_tab_is_disabled_on_its_own_screen(backend) -> None:
    """Round 2: the tab of the screen you are on is not clickable."""
    at = run_app(how=1)
    assert at.button(key="nav_how").disabled


@pytest.mark.parametrize(
    "query",
    [{"negotiations": 1}, {"scenario": 4}, {"attempt": 12}, {"how": 1}],
)
def test_home_tab_goes_home_from_every_screen(backend, query) -> None:
    """Note 12: "Home" (the home tab) goes home (Overview) from every
    screen."""
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(**query)
    at.button(key="nav_home").click().run()
    assert not at.exception
    assert "negotiations" not in at.query_params
    assert "scenario" not in at.query_params
    assert "attempt" not in at.query_params
    assert "how" not in at.query_params
    assert has_text(at, "What do you want to practise?")


def test_home_tab_is_disabled_on_the_overview(backend) -> None:
    """Round 2: the tab of the screen you are on is not clickable."""
    at = run_app()
    assert at.button(key="nav_home").disabled


@pytest.mark.parametrize(
    "query",
    [{"negotiations": 1}, {"scenario": 4}, {"attempt": 12}, {"how": 1}],
)
def test_logo_is_plain_text_not_a_button(backend, query) -> None:
    """Round 2: the logo is the wordmark in plain text — it goes nowhere."""
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(**query)
    assert not at.exception
    assert "logo_button" not in [b.key for b in at.button]
    assert any("AGORA MIND" in h for h in htmls(at))


def test_setup_shows_three_examples_and_plus(backend) -> None:
    """Note 5: the first set-up step offers the three examples and a "+"
    for a custom scenario — and the "+" starts the custom flow."""
    from test_sketch1 import EXAMPLE_CAR, EXAMPLE_FREELANCE, EXAMPLE_SALARY

    backend.scenarios = [EXAMPLE_SALARY, EXAMPLE_CAR, EXAMPLE_FREELANCE]
    at = run_app(new=1)
    assert not at.exception
    assert at.button(key="setup_example_1").label == "Ask for a raise"
    assert at.button(key="setup_example_2").label == "Buy for a better price"
    assert at.button(key="setup_example_3").label == "Quote a client"
    assert at.button(key="setup_example_other").label == "+"
    at.button(key="setup_example_other").click().run()
    assert not at.exception
    assert has_text(at, "Let's set this up together")
    assert not [b for b in at.button if (b.key or "").startswith("setup_example_")]


def test_how_it_works_video_is_bundled(backend) -> None:
    """Note 6: the How-it-works screen plays a bundled video of the real
    app — recorded from a real practice session, not a scripted demo."""
    video = api.HOW_IT_WORKS_VIDEO
    assert video.exists(), "record the real-usage video first (see DESIGN_PLAN.md)"
    assert video.stat().st_size > 10_000
    at = run_app(how=1)
    assert not at.exception
    assert has_text(at, "How it works")
    assert len(at.get("video")) == 1


def test_how_it_works_steps_state_the_round_counts(backend) -> None:
    """Note 8: the How-it-works steps say Easy lasts 3 rounds, Medium 5,
    Hard 10."""
    at = run_app(how=1)
    assert not at.exception
    assert has_text(at, "Easy lasts 3 rounds, Medium 5, Hard 10.")
