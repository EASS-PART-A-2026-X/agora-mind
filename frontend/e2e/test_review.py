"""Real browser audit. Set AGORA_CAPTURE_DIR to save the full design matrix."""

import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect
from test_responsive_design import navigate

import api

pytestmark = pytest.mark.filterwarnings(
    "ignore:Session-scoped fixtures defined as instance methods"
    ":pytest.PytestRemovedIn10Warning"
)


@pytest.fixture(autouse=True)
def isolated(base_url, monkeypatch):
    if base_url != "http://localhost:8601":
        pytest.fail("Use only the isolated agora-e2e stack on localhost:8601")
    monkeypatch.setattr(api, "BACKEND_URL", "http://127.0.0.1:8100")


@pytest.fixture
def example():
    return next(s for s in api.list_scenarios() if s["title"] == "Buying a used car")


def action(page, name):
    return page.get_by_role("button", name=name, exact=True)


def open_latest(page, scenario_id):
    """Through My negotiations: a fresh load always opens on Home, whatever
    the URL says. The row opens the latest try, or the room if there is none."""
    page.goto("/")
    expect(page.get_by_text("What do you want to practise?")).to_be_visible()
    navigate(page, "My negotiations")
    page.locator(f".st-key-neg-action-{scenario_id}").get_by_role("button").click()


COUNTERPART_QUESTION = (
    "Who are you negotiating with? Give their name, and what their role is — "
    "for example, your manager Tom, or Dana the seller."
)


def test_leave_request_moves_only_after_a_reason_and_reviews_the_exchange(page):
    scenario = api.create_scenario(
        title="Fictional leave negotiation",
        counterpart="Manager",
        kind="JOB_TERMS",
        difficulty="MEDIUM",
        items=[
            {
                "name": "Days off",
                "unit": "DAYS",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 5,
                "walk_away_value": 5,
            }
        ],
    )
    aid = None
    try:
        aid = api.create_attempt(scenario["id"])["id"]
        opening = api.send_round(aid, "I need time off for my wedding.")
        open_latest(page, scenario["id"])
        field = page.get_by_test_id("stChatInput").locator("textarea")
        field.fill("h")
        field.press("Enter")
        # Note 10: any non-empty message gets a round — even one letter.
        clock = page.locator('[class*="st-key-round-clock"]')
        expect(clock.get_by_text("Round 3 of 5", exact=True)).to_be_visible()
        assert api.get_attempt(aid)["rounds_used"] == 2
        held = api.send_round(aid, "no")
        assert held["argument_strength"] == "WEAK"
        assert held["counterpart_offer"] == opening["counterpart_offer"]
        trade = api.send_round(
            aid, "I can cover the weekend in exchange for the time off I need."
        )
        assert trade["argument_moved"]
        assert (
            trade["counterpart_offer"][0]["value"]
            > held["counterpart_offer"][0]["value"]
        )
        api.close_attempt(aid, "DEAL")
        open_latest(page, scenario["id"])
        # The outcome table shows the walk-away point; the sentence under
        # the heading says how many items closed at or past it. (The old
        # "Your walk-away point was …" debrief card is gone.)
        expect(page.get_by_text("Your walk-away point", exact=True)).to_be_visible()
        expect(
            page.get_by_text(
                "items closed at or past your walk-away point", exact=False
            )
        ).to_be_visible()
        action(page, "Get feedback").click()
        expect(page.get_by_text("Next time", exact=True)).to_be_visible()
        review = page.get_by_text("Review your messages by round", exact=True)
        quote = page.get_by_text(
            "You wrote “I need time off for my wedding.”", exact=True
        )
        expect(quote).to_be_hidden()
        review.click()
        expect(quote).to_be_visible()
    finally:
        if aid is not None:
            api.delete_attempt(aid)
        api.delete_scenario(scenario["id"])


@pytest.mark.parametrize("theme", ["light"])
def test_layout(page: Page, example, theme):
    """Check all eight views with real data, including a two-term price negotiation."""
    output = os.getenv("AGORA_CAPTURE_DIR")
    widths = [360, 390, 768, 1024, 1440, 1920] if output else [390, 1440]
    if output and os.getenv("AGORA_WIDTHS"):
        widths = [int(n) for n in os.environ["AGORA_WIDTHS"].split(",")]
    page.emulate_media(reduced_motion="reduce")

    def review(view):
        expect(page.get_by_test_id("stException")).to_have_count(0)
        for width in sorted(widths, reverse=True):
            height = 844 if width < 700 else 1000
            page.set_viewport_size({"width": width, "height": height})
            if width < 700:
                # Streamlit collapses navigation asynchronously on desktop-to-phone
                # resize. Capture the actual screen, even on a slow CI worker.
                page.wait_for_function(
                    """() => {
                    const nav=document.querySelector('[data-testid="stSidebar"]');
                    return !nav || getComputedStyle(nav).visibility === 'hidden'
                        || nav.getBoundingClientRect().right <= 1;
                }""",
                    timeout=5000,
                )
            page.evaluate("""async () => {
                await document.fonts.ready;
                const imgs=[...document.images];
                await Promise.all(imgs.map(i=>i.decode().catch(()=>{})));
                const frame=requestAnimationFrame;
                await new Promise(r=>frame(()=>frame(r)));
                document.querySelectorAll("section, main, .stMain").forEach(
                    el=>el.scrollTop=0
                );
            }""")
            assert page.evaluate("""() => {
                const selector='[data-testid="stMainBlockContainer"]';
                const main=document.querySelector(selector);
                return main.scrollWidth <= main.clientWidth+1 &&
                       document.documentElement.scrollWidth <= innerWidth+1;
            }"""), (theme, view, width)
            if output:
                page.screenshot(
                    path=Path(output) / f"{view}-{theme}-{width}.jpg",
                    animations="disabled",
                    quality=88,
                )

        page.set_viewport_size({"width": 1440, "height": 1000})

    sid = example["id"]
    page.goto("/")
    expect(page.get_by_text("What do you want to practise?")).to_be_visible()
    review("overview")
    action(page, "Start practising").click()
    expect(page.get_by_placeholder("Type your answer…")).to_be_visible()
    review("setup")
    open_latest(page, sid)
    expect(action(page, "Start practice chat")).to_be_visible()
    review("room")
    action(page, "Edit").click()
    expect(page.get_by_role("dialog", name="Edit negotiation")).to_be_visible()
    review("edit")
    aid = api.create_attempt(sid)["id"]
    try:
        open_latest(page, sid)
        expect(action(page, "Enter practice chat")).to_be_visible()
        review("intro")
        action(page, "Enter practice chat").click()
        composer = page.get_by_test_id("stChatInput").locator("textarea")
        composer.fill("What flexibility do you have on price?")
        composer.press("Enter")
        # Their first offer repeats the starting numbers: nothing to accept yet.
        expect(action(page, "Accept this offer")).to_be_disabled()
        composer.fill("I have a competing offer from another seller.")
        composer.press("Enter")
        expect(action(page, "Accept this offer")).to_be_enabled()
        review("practice")
        action(page, "Accept this offer").click()
        action(page, "Get feedback").click()
        expect(action(page, "Write it again")).to_be_visible()
        review("outcome")
        action(page, "Practice history").click()
        expect(action(page, "View summary")).to_be_visible()
        review("history")
    finally:
        api.delete_attempt(aid)


def test_reload_saved_draft_and_discard(page: Page):
    """The backend must restore a real in-progress setup across browser sessions."""
    assert api.get_draft() is None, "Start this test with a clean e2e workspace"
    title = "Fictional office lease review"
    try:
        page.goto("/")
        action(page, "Start practising").click()
        field = page.get_by_placeholder("Type your answer…")
        field.fill(title)
        field.press("Enter")
        expect(page.get_by_text(COUNTERPART_QUESTION, exact=True)).to_be_visible()
        page.reload()
        navigate(page, "My negotiations")
        action(page, "New negotiation").click()
        resume = page.get_by_role("radio", name="Continue", exact=True)
        resume.click()
        expect(page.get_by_text(title, exact=True)).to_be_visible()
        expect(page.get_by_text(COUNTERPART_QUESTION, exact=True)).to_be_visible()
        action(page, "Discard").click()
        page.get_by_role("dialog").get_by_role("button", name="Discard").click()
        # No status bar: the Overview simply shows, and the draft is gone.
        expect(page.get_by_text("Set-up discarded.", exact=True)).to_have_count(0)
        expect(
            page.get_by_text("What do you want to practise?", exact=True)
        ).to_be_visible()
        assert api.get_draft() is None
    finally:
        draft = api.get_draft()
        if draft and draft.get("answers", {}).get("title") == title:
            api.delete_draft()


def test_last_round_then_replay_preserves_the_deal(page: Page):
    # A HARD example: the test needs all 10 rounds.
    hard = next(s for s in api.list_scenarios() if s["title"] == "New job offer")
    parent = api.create_attempt(hard["id"])["id"]
    fork = None
    # Three different points: their offer has to move before it can be accepted.
    points = {
        2: "I have a competing offer with a higher salary.",
        4: "If you raise the salary, I can start a month earlier in exchange.",
        6: "Another company would let me work from home twice a week.",
    }
    try:
        for n in range(1, 10):
            api.send_round(
                parent, points.get(n, f"Could we discuss the offer in round {n}?")
            )
        open_latest(page, hard["id"])
        field = page.get_by_test_id("stChatInput").locator("textarea")
        field.fill("Can you improve the signing bonus?")
        field.press("Enter")
        expect(
            page.get_by_text(
                "That's 10 rounds. Accept the offer or walk away.", exact=True
            )
        ).to_be_visible()
        expect(field).to_have_count(0)
        # After the last round the decision is also under the conversation.
        action(page, "Accept this offer").last.click()
        expect(action(page, "Get feedback")).to_be_visible()
        original = api.get_attempt(parent)
        assert original["status"] == "DEAL"
        assert original["rounds_used"] == 10
        fork = api.fork_attempt(parent, 10, "Would a faster handover help?")
        assert fork["rounds_used"] == 10
        assert api.get_attempt(parent) == original
        open_latest(page, hard["id"])
        expect(
            page.get_by_text("Would a faster handover help?", exact=True)
        ).to_be_visible()
        expect(
            page.get_by_text("Can you improve the signing bonus?", exact=True)
        ).to_have_count(0)
        # Round 4: the message index is gone — the thread has no "Find a
        # message", no "Go to round N" links, on any width.
        page.set_viewport_size({"width": 390, "height": 844})
        expect(page.get_by_text("Find a message")).to_have_count(0)
        expect(page.get_by_text("Hide message index")).to_have_count(0)
        expect(
            page.get_by_role("link", name=re.compile(r"Go to round \d+"))
        ).to_have_count(0)
    finally:
        if fork:
            api.delete_attempt(fork["id"])
        api.delete_attempt(parent)
