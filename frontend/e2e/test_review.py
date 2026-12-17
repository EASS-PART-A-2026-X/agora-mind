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
