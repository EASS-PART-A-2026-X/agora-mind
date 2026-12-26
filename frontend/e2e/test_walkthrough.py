"""Home and How-it-works checks on the isolated site, with touch sizes.

The scripted text walkthrough is gone: "See how it works" opens the
How-it-works screen — a short video of the real app, or, until the recording
exists, real screenshots with captions. It never writes to the backend, and
it never touches a saved set-up draft.
"""

import os
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

import api

pytestmark = pytest.mark.filterwarnings(
    "ignore:Session-scoped fixtures defined as instance methods"
    ":pytest.PytestRemovedIn10Warning"
)


@pytest.mark.parametrize("width", [360, 390, 768, 1024, 1440])
def test_home_and_how_it_works(page: Page, base_url, monkeypatch, width):
    assert base_url == "http://localhost:8601"
    monkeypatch.setattr(api, "BACKEND_URL", "http://127.0.0.1:8100")
    before = api.list_attempts(), api.get_draft()
    page.set_viewport_size({"width": width, "height": 844 if width < 700 else 1000})
    page.emulate_media(reduced_motion="reduce")
    page.goto("/")

    def tap(name):
        target = page.get_by_role("button", name=name, exact=True)
        expect(target).to_be_visible()
        assert target.bounding_box()["height"] >= 44
        target.click()

    def capture(name):
        expect(page.get_by_test_id("stException")).to_have_count(0)
        page.evaluate("""async () => {
            await document.fonts.ready;
            const imgs=[...document.images];
            await Promise.all(imgs.map(i=>i.decode().catch(()=>{})));
            document.querySelector('[data-testid="stMain"]').scrollTop=0;
            const frame=requestAnimationFrame;
            await new Promise(resolve=>frame(()=>frame(resolve)));
        }""")
        assert page.evaluate("""() => {
            const main=document.querySelector('[data-testid="stMainBlockContainer"]');
            return main.scrollWidth <= main.clientWidth + 1 &&
              document.documentElement.scrollWidth <= innerWidth + 1;
        }""")
        if output := os.getenv("AGORA_CAPTURE_DIR"):
            page.screenshot(
                path=Path(output) / f"{name}-{width}.jpg",
                quality=90,
                animations="disabled",
            )

    # The Sketch 1 home: black hero, Athena statue photo, the practice cards.
    athena = page.locator("img.hero-athena")
    expect(athena).to_be_visible()
    expect(athena).to_have_js_property("complete", True)
    assert athena.evaluate("image => image.naturalWidth > 0")
    expect(page.get_by_text("WHAT WOULD YOU TRADE FOR MORE?")).to_be_visible()
    expect(page.get_by_text("What do you want to practise?")).to_be_visible()
    # The top bar: plain wordmark (not a button), Home / My negotiations /
    # How it works; the active Home tab is disabled, not clickable.
    expect(page.get_by_role("button", name="Home")).to_be_disabled()
    expect(page.locator(".st-key-logo")).to_have_count(1)
    if width in (390, 1440):
        capture("home")

    # "See how it works" opens the How-it-works screen with a real video
    # element (or the screenshot fallback) — never a traceback.
    tap("See how it works")
    expect(page.get_by_role("heading", name="How it works")).to_be_visible()
    expect(page.get_by_text("Pick what to practise")).to_be_visible()
    expect(page.get_by_text("Practise the conversation")).to_be_visible()
    expect(page.get_by_text("See how it went")).to_be_visible()
    expect(page.get_by_test_id("stException")).to_have_count(0)
    if width in (390, 1440):
        capture("how-it-works")

    # Back home, then into the set-up: opening it writes nothing.
    tap("Home")
    expect(page.get_by_text("What do you want to practise?")).to_be_visible()
    assert before == (api.list_attempts(), api.get_draft())


@pytest.mark.parametrize("mobile", [True, False], ids=["touch", "keyboard"])
def test_home_cards_are_keyboard_and_touch_targets(browser, base_url, mobile):
    assert base_url == "http://localhost:8601"
    with browser.new_context(
        viewport={"width": 390, "height": 844}
        if mobile
        else {"width": 1280, "height": 800},
        device_scale_factor=2 if mobile else 1,
        is_mobile=mobile,
        has_touch=mobile,
    ) as context:
        page = context.new_page()
        page.goto(base_url)

        def activate(name):
            control = page.get_by_role("button", name=name, exact=True)
            expect(control).to_be_enabled()
            if mobile:
                control.tap()
            else:
                control.focus()
                expect(control).to_be_focused()
                page.keyboard.press("Enter")

        # A practice card opens its example's review; the "+" card reveals
        # the rest of the built-in examples.
        activate("Ask for a raise")
        expect(page.get_by_text("Here's the example, ready to review.")).to_be_visible()
        activate("Home")
        activate("Show all examples")
        expect(page.get_by_role("button", name="Gym membership")).to_be_visible()
        expect(page.get_by_test_id("stException")).to_have_count(0)
