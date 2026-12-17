"""Real browser audit. Set AGORA_CAPTURE_DIR to save the full design matrix."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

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


@pytest.mark.parametrize("theme", ["light", "dark"])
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
    page.goto(f"/?theme={theme}")
    expect(action(page, "Open Buying a used car")).to_be_visible()
    review("overview")
    page.goto(f"/?new=1&theme={theme}")
    expect(page.get_by_placeholder("Type your answer…")).to_be_visible()
    review("setup")
    page.goto(f"/?scenario={sid}&theme={theme}")
    expect(action(page, "Start practice chat")).to_be_visible()
    review("room")
    action(page, "Edit").click()
    expect(page.get_by_role("dialog", name="Edit negotiation")).to_be_visible()
    review("edit")
    aid = api.create_attempt(sid)["id"]
    try:
        page.goto(f"/?attempt={aid}&theme={theme}")
        expect(action(page, "Enter practice chat")).to_be_visible()
        review("intro")
        action(page, "Enter practice chat").click()
        composer = page.get_by_test_id("stChatInput").locator("textarea")
        composer.fill("What flexibility do you have on price?")
        composer.press("Enter")
        expect(action(page, "Accept this offer")).to_be_visible()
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
        page.goto("/?new=1")
        field = page.get_by_placeholder("Type your answer…")
        field.fill(title)
        field.press("Enter")
        expect(page.get_by_text("Who's on the other side?", exact=True)).to_be_visible()
        page.reload()
        resume = page.get_by_role("radio", name="Continue", exact=True)
        resume.click()
        expect(page.get_by_text(title, exact=True)).to_be_visible()
        expect(page.get_by_text("Who's on the other side?", exact=True)).to_be_visible()
        action(page, "Discard").click()
        page.get_by_role("dialog").get_by_role("button", name="Discard").click()
        expect(page.get_by_text("Set-up discarded.", exact=True)).to_be_visible()
        assert api.get_draft() is None
    finally:
        draft = api.get_draft()
        if draft and draft.get("answers", {}).get("title") == title:
            api.delete_draft()


def test_last_round_then_replay_preserves_the_deal(page: Page, example):
    parent = api.create_attempt(example["id"])["id"]
    fork = None
    try:
        for n in range(1, 10):
            api.send_round(parent, f"Could we discuss the offer in round {n}?")
        page.goto(f"/?attempt={parent}")
        action(page, "Enter practice chat").click()
        field = page.get_by_test_id("stChatInput").locator("textarea")
        field.fill("Can you improve the warranty?")
        field.press("Enter")
        expect(
            page.get_by_text(
                "That's 10 rounds. Accept the offer or walk away.", exact=True
            )
        ).to_be_visible()
        expect(field).to_have_count(0)
        action(page, "Accept this offer").click()
        expect(action(page, "Get feedback")).to_be_visible()
        original = api.get_attempt(parent)
        assert original["status"] == "DEAL"
        assert original["rounds_used"] == 10
        fork = api.fork_attempt(parent, 10, "Would a faster handover help?")
        assert fork["rounds_used"] == 10
        assert api.get_attempt(parent) == original
        page.goto(f"/?attempt={fork['id']}")
        action(page, "Enter practice chat").click()
        expect(
            page.get_by_text("Would a faster handover help?", exact=True)
        ).to_be_visible()
        expect(
            page.get_by_text("Can you improve the warranty?", exact=True)
        ).to_have_count(0)
        # The full index should still be reachable on a phone after changing tries.
        page.set_viewport_size({"width": 390, "height": 844})
        action(page, "Find a message").click()
        jump = page.get_by_role("link", name="Go to round 10", exact=True)
        target = f"#message-{fork['rounds'][-1]['id']}"
        expect(jump).to_have_attribute("href", target)
        jump.click()
        expect(page.locator(target)).to_be_in_viewport()
        action(page, "Hide message index").click()
        expect(jump).to_have_count(0)
    finally:
        if fork:
            api.delete_attempt(fork["id"])
        api.delete_attempt(parent)
