"""Interactive example and touch-size checks on the isolated site."""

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
def test_walkthrough(page: Page, base_url, monkeypatch, width):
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
            const imgs=document.querySelectorAll('.agora-scene img');
            await Promise.all([...imgs].map(i=>i.decode()));
            document.querySelector('[data-testid="stMain"]').scrollTop=0;
            const frame=requestAnimationFrame;
            await new Promise(resolve=>frame(()=>frame(resolve)));
        }""")
        assert page.evaluate("""() => {
            const main=document.querySelector('[data-testid="stMainBlockContainer"]');
            return main.scrollWidth <= main.clientWidth + 1 &&
              [...document.querySelectorAll('.st-key-tour button')].every(b=>{
                const rect=b.getBoundingClientRect();
                return rect.left >= -1 && rect.right <= innerWidth + 1;
              });
        }""")
        if output := os.getenv("AGORA_CAPTURE_DIR"):
            page.screenshot(
                path=Path(output) / f"{name}-{width}.jpg",
                quality=90,
                animations="disabled",
            )

    if width in (390, 1440):
        brand = ".st-key-mobile-brand" if width == 390 else ".st-key-logo"
        expect(page.locator(f"{brand} .brand-wordmark")).to_be_visible()
        expect(page.locator(".st-key-practice-pass")).to_be_visible()
        page.evaluate("""async () => {
            await Promise.all(["backgrounds/balance.webp", "branding/mark.svg",
                "backgrounds/olive-hills.webp"].map(path => {
                const img = new Image();
                img.src = "/app/static/" + path;
                return img.decode();
            }));
        }""")
        capture("home")
    tap("How it works")
    expect(
        page.get_by_role("heading", name="What matters most to you?")
    ).to_be_visible()
    expect(page.get_by_role("button", name="Try a reply")).to_be_disabled()
    tap("More time off")
    expect(page.get_by_role("button", name="Try a reply")).to_be_enabled()
    capture("prepare")
    tap("Try a reply")
    expect(page.get_by_role("button", name="See the review")).to_be_disabled()
    tap("If salary is fixed, could we discuss extra vacation days?")
    expect(page.get_by_text("You opened a second topic", exact=False)).to_be_visible()
    capture("choose")
    tap("See the review")
    expect(page.get_by_text("What changed?")).to_be_visible()
    capture("review")
    tap("Try the other reply")
    expect(
        page.get_by_text("You kept the focus on salary", exact=False)
    ).to_be_visible()
    tap("Restart demo")
    expect(page.get_by_role("button", name="Try a reply")).to_be_disabled()
    tap("Exit demo")
    expect(page.locator(".st-key-overview-header")).to_be_visible()
    assert before == (api.list_attempts(), api.get_draft())


@pytest.mark.parametrize("mobile", [True, False], ids=["touch", "keyboard"])
def test_walkthrough_input(browser, base_url, mobile):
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

        activate("How it works")
        activate("Higher salary")
        activate("Try a reply")
        activate("Could you go any higher on salary?")
        activate("See the review")
        expect(page.get_by_text("What changed?")).to_be_visible()
        activate("Exit demo")
        expect(page.locator(".st-key-overview-header")).to_be_visible()
        if mobile:
            # The arrow at the far right is part of the ticket's tap target.
            ticket = page.locator(".st-key-practice-pass")
            expect(ticket).to_be_visible()
            ticket.scroll_into_view_if_needed()
            box = ticket.bounding_box()
            page.touchscreen.tap(
                box["x"] + box["width"] - 25, box["y"] + box["height"] / 2
            )
            expect(page.get_by_text("The negotiation room", exact=True)).to_be_visible()
        expect(page.get_by_test_id("stException")).to_have_count(0)
