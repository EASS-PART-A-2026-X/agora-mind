"""Sketch 1 round (DESIGN_PLAN.md): the Athena hero, the top navigation,
the My negotiations list, the set-up's example choice, and the edit-with-
tries copy — plus the rule that search and microphone stay out."""

import json

import httpx
import pytest
from conftest import (
    SCENARIO,
    argument,
    attempt,
    has_text,
    htmls,
    item,
    round_,
    run_app,
    shown,
    summary,
)


def body(route) -> dict:
    return json.loads(route.calls.last.request.content)


EXAMPLE_SALARY = {
    **SCENARIO,
    "id": 1,
    "title": "Annual salary review",
    "counterpart": "my manager",
    "difficulty": "MEDIUM",
    "meeting_at": "2026-12-03T09:00:00Z",
    "is_example": True,
}
EXAMPLE_CAR = {
    **SCENARIO,
    "id": 2,
    "title": "Buying a used car",
    "kind": "PURCHASE",
    "counterpart": "a private seller",
    "counterpart_role": "Private seller",
    "difficulty": "EASY",
    "meeting_at": None,
    "is_example": True,
    "items": [item(11, 1, "Price", "CURRENCY", "LESS", 62000.0, 54000.0, 58000.0)],
}
EXAMPLE_FREELANCE = {
    **SCENARIO,
    "id": 3,
    "title": "Website redesign quote",
    "kind": "FREELANCE",
    "counterpart": "a startup founder",
    "difficulty": "HARD",
    "meeting_at": None,
    "is_example": True,
    "items": [item(12, 1, "Hourly rate", "CURRENCY", "MORE", 250.0, 320.0, 270.0)],
}


# --- Sketch 1 hero ---


def test_sketch1_hero(backend) -> None:
    at = run_app()
    assert not at.exception
    assert any("WHAT WOULD YOU" in h for h in htmls(at))
    assert any("athena-black.webp" in h for h in htmls(at))
    assert has_text(
        at, "Rehearse the hard conversation here, before you have it for real."
    )
    assert at.button(key="overview_practise").label == "Start practising"
    assert at.button(key="home_demo").label == "See how it works"
    # Notes 3, 4, 11: no "next conversation" card, no progress card.
    assert not has_text(at, "Your next conversation")
    assert not has_text(at, "Your progress")
    # Note 5: the "+" card for a custom scenario sits next to the examples.
    assert at.button(key="practice_custom").label == "Create your own scenario"


def test_overview_shows_the_three_examples_and_plus(backend) -> None:
    backend.scenarios = [EXAMPLE_SALARY, EXAMPLE_CAR, EXAMPLE_FREELANCE]
    at = run_app()
    assert not at.exception
    assert has_text(at, "What do you want to practise?")
    assert at.button(key="practice_1").label == "Practise this"
    assert at.button(key="practice_2").label == "Practise this"
    assert at.button(key="practice_3").label == "Practise this"
    assert at.button(key="practice_custom").label == "Create your own scenario"


# --- top navigation ---


def test_top_nav_routes_to_the_three_screens(backend) -> None:
    at = run_app()
    assert not at.exception
    assert at.button(key="nav_home").label == "Home"
    assert at.button(key="nav_negotiations").label == "My negotiations"
    assert at.button(key="nav_how").label == "How it works"
    at.button(key="nav_negotiations").click().run()
    assert not at.exception
    assert at.query_params["negotiations"] == "1"
    assert has_text(at, "My negotiations")
    at.button(key="nav_home").click().run()
    assert not at.exception
    assert "negotiations" not in at.query_params
    assert has_text(at, "What do you want to practise?")


def test_top_nav_how_it_works_opens_the_how_screen(backend) -> None:
    # Note 12: "How it works" works from every screen — it is a screen of
    # its own now, not a walkthrough. Note 6: a short video of the real app,
    # or, until the recording exists, real screenshots with captions.
    at = run_app()
    at.button(key="nav_how").click().run()
    assert not at.exception
    assert at.query_params["how"] == "1"
    assert has_text(at, "How it works")
    assert has_text(at, "Pick what to practise")
    assert has_text(at, "Practise the conversation")
    assert has_text(at, "See how it went")
    assert at.button(key="how_start").label == "Start practising"


def test_how_it_works_opens_from_my_negotiations_too(three_states) -> None:
    # Note 12: the tab works from every screen, including My negotiations.
    at = run_app(negotiations=1)
    at.button(key="nav_how").click().run()
    assert not at.exception
    assert at.query_params["how"] == "1"
    assert has_text(at, "How it works")


def test_logo_is_plain_text_not_a_button(three_states) -> None:
    # Round 2: the logo is the wordmark in plain text — it goes nowhere.
    # Home is the way home from every screen.
    at = run_app(negotiations=1)
    assert "logo_button" not in [b.key for b in at.button]
    assert any("AGORA MIND" in h for h in htmls(at))
    at.button(key="nav_home").click().run()
    assert not at.exception
    assert "negotiations" not in at.query_params
    assert has_text(at, "What do you want to practise?")
    at = run_app(scenario=4)
    at.button(key="nav_home").click().run()
    assert not at.exception
    assert "scenario" not in at.query_params
    assert has_text(at, "What do you want to practise?")


# --- My negotiations ---


@pytest.fixture
def three_states(backend):
    """One negotiation in progress, one not started, one finished."""
    in_progress = {**SCENARIO, "id": 4}
    not_started = {
        **SCENARIO,
        "id": 7,
        "title": "Car purchase",
        "meeting_at": "2026-01-03T09:00:00Z",
    }
    finished = {**SCENARIO, "id": 9, "title": "Website quote"}
    backend.scenarios = [finished, not_started, in_progress]  # newest first
    backend.attempts = [
        attempt(
            12,
            [
                round_(201, 12, 1, "Hello.", offers=(18000.0, 12.0)),
                round_(202, 12, 2, "More please.", offers=(18380.0, 12.0)),
            ],
        ),
        {
            **attempt(11, [round_(201, 11, 1, "Hello.")], status="DEAL", scenario_id=9),
            "closed_at": "2026-12-04T10:00:00Z",
        },
    ]
    return backend


def test_my_negotiations_tabs_counts_and_rows(three_states) -> None:
    at = run_app(negotiations=1)
    assert not at.exception
    assert has_text(at, "My negotiations")
    pills = at.pills(key="negotiations_tab")
    assert [shown(o) for o in pills.options] == [
        "All 3",
        "In progress 1",
        "Not started 1",
        "Finished 1",
    ]
    assert has_text(at, "Round 3 of 5 · Offer 18,380, goal 21,000")
    assert has_text(at, "Not started")
    assert has_text(at, "Finished: deal · Agreed on 4 December")
    assert has_text(at, "My manager, Team lead")
    assert at.button(key="neg_action_4").label == "Continue"
    assert at.button(key="neg_action_7").label == "Start"
    assert at.button(key="neg_action_9").label == "See review"
    assert at.button(key="negotiations_new").label == "New negotiation"


def test_my_negotiations_tab_filters_the_rows(three_states) -> None:
    at = run_app(negotiations=1)
    at.pills(key="negotiations_tab").set_value("finished").run()
    assert not at.exception
    assert has_text(at, "Finished: deal · Agreed on 4 December")
    assert not has_text(at, "Round 3 of 5")
    assert not has_text(at, "Not started")


def test_my_negotiations_row_actions_open_the_right_screen(three_states) -> None:
    at = run_app(negotiations=1)
    at.button(key="neg_action_4").click().run()
    assert not at.exception
    assert at.query_params["attempt"] == "12"
    at = run_app(negotiations=1)
    at.button(key="neg_action_7").click().run()
    assert not at.exception
    assert at.query_params["scenario"] == "7"
    assert has_text(at, "The negotiation room")
    at = run_app(negotiations=1)
    at.button(key="neg_action_9").click().run()
    assert not at.exception
    assert at.query_params["attempt"] == "11"


def test_my_negotiations_new_opens_the_setup(three_states) -> None:
    at = run_app(negotiations=1)
    at.button(key="negotiations_new").click().run()
    assert not at.exception
    assert at.query_params["new"] == "1"
    assert has_text(at, "Let's set this up together")


def test_my_negotiations_has_no_search_or_microphone(three_states) -> None:
    at = run_app(negotiations=1)
    assert not at.exception
    assert not has_text(at, "Search")
    assert not [b for b in at.button if "search" in (b.key or "").lower()]
    assert not [b for b in at.button if "mic" in (b.key or "").lower()]
    assert not [w for w in at.text_input if "search" in (w.key or "").lower()]


# --- set-up: choose an example, review it, edit it, then create ---


def test_setup_offers_the_three_examples_first(backend) -> None:
    backend.scenarios = [EXAMPLE_SALARY, EXAMPLE_CAR, EXAMPLE_FREELANCE]
    at = run_app(new=1)
    assert not at.exception
    assert has_text(at, "Start from an example, or choose something else.")
    assert at.button(key="setup_example_1").label == "Ask for a raise"
    assert at.button(key="setup_example_2").label == "Buy for a better price"
    assert at.button(key="setup_example_3").label == "Quote a client"
    assert at.button(key="setup_example_other").label == "+"  # note 5: "+" for custom


def test_setup_something_else_goes_back_to_free_text(backend) -> None:
    backend.scenarios = [EXAMPLE_SALARY, EXAMPLE_CAR, EXAMPLE_FREELANCE]
    at = run_app(new=1)
    at.button(key="setup_example_other").click().run()
    assert not at.exception
    assert not [b for b in at.button if (b.key or "").startswith("setup_example_")]
    assert has_text(at, "Let's set this up together")


def test_setup_example_prefills_review_and_create(backend, mock) -> None:
    backend.scenarios = [EXAMPLE_SALARY, EXAMPLE_CAR, EXAMPLE_FREELANCE]
    backend.arguments[1] = [argument(31, "I have data.", "LEAD")]
    created = {**EXAMPLE_SALARY, "id": 5, "is_example": False}
    post = mock.post("/scenarios").mock(
        side_effect=lambda request: (
            backend.scenarios.insert(0, created) or httpx.Response(201, json=created)
        )
    )
    args = mock.post("/scenarios/5/arguments").respond(
        201, json=argument(32, "I have data.", "LEAD")
    )
    at = run_app(new=1)
    at.button(key="setup_example_1").click().run()
    assert not at.exception
    # The review card: the example's values, editable in place.
    assert has_text(at, "Here's the example, ready to review.")
    assert at.text_input(key="draft_title").value == "Annual salary review"
    # The items live in the review table (a data editor), not in text.
    table = at.data_editor(key="draft_items").value
    assert "Monthly salary" in table["Item"].tolist()
    assert 18000.0 in table["Now"].tolist()
    # Edit the title in the review, then create.
    at.text_input(key="draft_title").set_value("Raise talk 2027").run()
    assert not at.exception
    at.button(key="setup_create").click().run()
    assert not at.exception
    sent = body(post)
    assert sent["title"] == "Raise talk 2027"
    assert sent["kind"] == "JOB_TERMS"
    # Round 5: the example's difficulty, role and traits are kept at
    # creation (they used to be dropped, so an EASY example came back
    # MEDIUM with no role). "Before you start" still confirms the
    # difficulty — the pill just defaults to the example's level.
    assert sent["difficulty"] == "MEDIUM"
    assert sent["counterpart_role"] == "Team lead"
    assert sent["counterpart_traits"] == ["Budget-minded"]
    assert sent.get("context", "") == ""  # empty context is left out of the body
    assert sent["items"][0]["name"] == "Monthly salary"
    assert sent["items"][0]["target_value"] == 21000.0
    assert args.call_count == 1
    assert body(args) == {"text": "I have data.", "priority": "LEAD"}


# --- edit with tries: a new copy, the original untouched ---


def test_edit_with_tries_never_patches_the_original(backend, mock) -> None:
    backend.summaries[4] = summary(tries=2)
    patch = mock.patch("/scenarios/4").respond(200, json=SCENARIO)
    copy = {**SCENARIO, "id": 8, "title": "Salary review (Medium)"}
    route = mock.post("/scenarios/4/copy").mock(
        side_effect=lambda request: (
            backend.scenarios.insert(0, copy) or httpx.Response(201, json=copy)
        )
    )
    at = run_app(scenario=4)
    at.button(key="edit_4").click().run()
    at.button(key="edit_copy_4").click().run()
    assert not at.exception
    assert body(route) == {"difficulty": "MEDIUM"}
    assert patch.call_count == 0  # the original is never mutated
    assert at.query_params["scenario"] == "8"
    assert at.button(key="edit_8")  # the copy opens with its editor open
