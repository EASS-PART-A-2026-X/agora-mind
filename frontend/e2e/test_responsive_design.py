"""Responsive navigation and real practice, exclusively on the disposable stack.

Set AGORA_CAPTURE_DIR to keep screenshots for visual comparison with the
supplied references. Existing tests are deliberately left unchanged.
"""

import os
import uuid
from pathlib import Path

import pytest
from playwright.sync_api import expect

import api

pytestmark = pytest.mark.filterwarnings(
    "ignore:Session-scoped fixtures defined as instance methods"
    ":pytest.PytestRemovedIn10Warning"
)

WIDTHS = [320, 360, 390, 700, 701, 768, 1024, 1099, 1100, 1440, 1600, 1920]


@pytest.fixture(autouse=True)
def isolated_stack(base_url, monkeypatch):
    if base_url != "http://localhost:8601":
        pytest.fail("Run only against agora-e2e at http://localhost:8601")
    monkeypatch.setattr(api, "BACKEND_URL", "http://127.0.0.1:8100")


def navigate(page, label):
    if page.viewport_size["width"] <= 700:
        page.get_by_role("button", name="Navigation", exact=True).click()
    page.get_by_role("button", name=label, exact=True).click()
    expect(page.get_by_test_id("stPopoverBody")).to_be_hidden()


def capture(page, name, *, reset_scroll=True):
    expect(page.get_by_test_id("stException")).to_have_count(0)
    expect(page.get_by_test_id("stMainBlockContainer")).to_be_visible()
    expect(page.locator('[data-stale="true"]')).to_have_count(0)
    scrolled = page.evaluate("""async () => {
        await document.fonts.ready;
        await Promise.all([...document.images].map(i => i.decode()));
        const main = document.querySelector('[data-testid="stMainBlockContainer"]');
        for (let parent = main.parentElement; parent; parent = parent.parentElement) {
            if (parent.scrollTop > 1) return true;
        }
        return false;
    }""")
    if reset_scroll and scrolled and page.get_by_test_id("stChatInput").count():
        # Release chat's follow-the-latest-message behavior without pulling
        # beyond the top of the page and capturing browser rubber-banding.
        page.mouse.move(page.viewport_size["width"] / 2, 200)
        page.mouse.wheel(0, -1)
    if reset_scroll:
        page.evaluate("""async () => {
            const main = document.querySelector('[data-testid="stMainBlockContainer"]');
            for (let parent = main.parentElement; parent;
                 parent = parent.parentElement) {
                parent.scrollTop = 0;
            }
            window.scrollTo({top: 0, behavior: 'instant'});
            await new Promise(r => {
                requestAnimationFrame(() => requestAnimationFrame(r));
            });
        }""")
        expect(page.locator(".st-key-top-nav")).to_be_in_viewport()
    assert page.evaluate("""() => {
        const main = document.querySelector('[data-testid="stMainBlockContainer"]');
        return document.documentElement.scrollWidth <= innerWidth + 1
            && main.scrollWidth <= main.clientWidth + 1;
    }"""), (name, page.viewport_size)
    for image in page.locator("img").all():
        if image.is_visible():
            assert image.evaluate("i => i.complete && i.naturalWidth > 0")
    if output := os.getenv("AGORA_CAPTURE_DIR"):
        target = Path(output)
        target.mkdir(parents=True, exist_ok=True)
        page.screenshot(
            path=target / f"{name}-{page.viewport_size['width']}.png",
            animations="disabled",
        )


@pytest.mark.parametrize("width", WIDTHS)
def test_navigation_and_layout(page, width):
    page.set_viewport_size({"width": width, "height": 844 if width <= 700 else 1000})
    page.emulate_media(reduced_motion="reduce")
    page.goto("/")
    expect(
        page.get_by_role("heading", name="WHAT WOULD YOU TRADE FOR MORE?")
    ).to_be_visible()
    capture(page, "home")
    if width <= 700:
        page.get_by_role("button", name="Navigation", exact=True).click()
    expect(page.get_by_role("button", name="Home", exact=True)).to_be_disabled()
    page.get_by_role("button", name="My negotiations", exact=True).click()
    expect(page.locator(".st-key-overview-header")).to_have_count(0)
    expect(page.get_by_test_id("stPopoverBody")).to_be_hidden()
    expect(page.locator('[class*="st-key-neg-row-"]').first).to_be_visible()
    capture(page, "negotiations")

    if width <= 700:
        page.get_by_role("button", name="Navigation", exact=True).click()
    expect(
        page.get_by_role("button", name="My negotiations", exact=True)
    ).to_be_disabled()
    page.get_by_role("button", name="How it works", exact=True).click()
    expect(page.get_by_role("heading", name="How it works", exact=True)).to_be_visible()
    expect(page.get_by_test_id("stPopoverBody")).to_be_hidden()
    expect(page.locator('[class*="st-key-neg-row-"]')).to_have_count(0)
    capture(page, "guide")
    navigate(page, "Home")
    expect(
        page.get_by_role("heading", name="WHAT WOULD YOU TRADE FOR MORE?")
    ).to_be_visible()


@pytest.mark.parametrize("width", [390, 1600])
def test_real_conversation_and_review(page, width):
    scenario = api.create_scenario(
        title=f"Layout check {uuid.uuid4().hex[:6]}",
        kind="JOB_TERMS",
        counterpart="Tom",
        counterpart_role="Your manager",
        counterpart_traits=["Friendly", "Listens to facts"],
        difficulty="EASY",
        items=[
            {
                "name": "Salary",
                "unit": "CURRENCY",
                "direction": "MORE",
                "start_value": 15000,
                "target_value": 22000,
                "walk_away_value": 18000,
            },
            {
                "name": "Remote days",
                "unit": "DAYS",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 2,
                "walk_away_value": 1,
            },
        ],
    )
    try:
        page.set_viewport_size(
            {"width": width, "height": 844 if width <= 700 else 1000}
        )
        page.emulate_media(reduced_motion="reduce")
        page.goto("/")
        expect(
            page.get_by_role("button", name="Start practising", exact=True)
        ).to_be_visible()
        navigate(page, "My negotiations")
        row = page.locator(f".st-key-neg-row-{scenario['id']}")
        row.get_by_role("button", name="Start", exact=True).click()
        expect(
            page.get_by_role("heading", name=scenario["title"], exact=True)
        ).to_be_visible()
        capture(page, "room")
        page.get_by_role("button", name="Start practice chat", exact=True).click()
        page.get_by_role("button", name="Enter practice chat", exact=True).click()
        composer = page.get_by_placeholder("Your reply to Tom…")
        expect(composer).to_be_enabled()
        message = "Thanks for meeting me. I would like to discuss my salary."
        composer.fill(message)
        composer.press("Enter")
        expect(page.get_by_text(message, exact=True)).to_be_visible(timeout=45000)
        expect(page.get_by_role("button", name="Walk away", exact=True)).to_be_enabled()
        expect(
            page.get_by_role("button", name="Accept this offer", exact=True)
        ).to_be_disabled()
        capture(page, "conversation")
        panel = page.locator(".st-key-counterpart-panel")
        portrait = panel.locator("img.counterpart-bust")
        if width > 700:
            expect(
                page.get_by_role("heading", name=scenario["title"], exact=True)
            ).to_be_in_viewport(ratio=1)
            name_box = panel.get_by_text("TOM", exact=True).bounding_box()
            portrait_box = portrait.bounding_box()
            assert name_box["y"] + name_box["height"] <= portrait_box["y"]
            expect(portrait).to_be_in_viewport(ratio=1)
            advisor = page.locator(".st-key-offer-statue img")
            expect(advisor).to_be_in_viewport(ratio=1)
            assert advisor.evaluate("""img => {
                const r = img.getBoundingClientRect();
                return document.elementFromPoint(r.x + r.width / 2,
                    r.y + r.height * .9) === img;
            }"""), "The fixed input must not cover the lower part of the statue"
        else:
            expect(panel).to_be_hidden()
            expect(portrait).to_be_hidden()
            table = page.locator(".st-key-mobile-table")
            expect(table).to_be_in_viewport(ratio=1)
            position = table.bounding_box()
            page.mouse.move(width / 2, 520)
            page.mouse.wheel(0, 500)
            expect(table).to_be_in_viewport(ratio=1)
            assert abs(table.bounding_box()["y"] - position["y"]) < 1
        page.get_by_role("button", name="Walk away", exact=True).click()
        expect(
            page.get_by_role("heading", name="No deal this time.", exact=True)
        ).to_be_visible()
        capture(page, "outcome")
        page.get_by_role("button", name="Back to the conversation", exact=True).click()
        expect(page.get_by_text(message, exact=True)).to_be_visible()
        expect(page.get_by_test_id("stChatInput")).to_have_count(0)
        capture(page, "saved-conversation")
        navigate(page, "My negotiations")
        row.get_by_role("button", name="See review", exact=True).click()
        expect(
            page.get_by_role("heading", name="No deal this time.", exact=True)
        ).to_be_visible()
    finally:
        for attempt in reversed(api.list_attempts(scenario["id"])):
            api.delete_attempt(attempt["id"])
        api.delete_scenario(scenario["id"])


@pytest.mark.parametrize("mobile", [True, False])
def test_example_card_accepts_touch_and_keyboard(browser, base_url, mobile):
    original_draft = api.get_draft()
    example = min(
        (
            s
            for s in api.list_scenarios()
            if s["is_example"] and s["kind"] == "JOB_TERMS"
        ),
        key=lambda s: s["id"],
    )
    try:
        with browser.new_context(
            viewport={"width": 390 if mobile else 1600, "height": 1000},
            is_mobile=mobile,
            has_touch=mobile,
        ) as context:
            page = context.new_page()
            page.goto(base_url)
            card = page.locator(f".st-key-practice-{example['id']}")
            expect(card).to_be_visible()
            if mobile:
                card.tap(position={"x": 24, "y": 24})
            else:
                action = card.get_by_role("button", name="Practise this", exact=True)
                action.focus()
                expect(action).to_be_focused()
                page.keyboard.press("Enter")
            expect(page.get_by_label("Title", exact=True)).to_have_value(
                example["title"]
            )
            capture(page, "example-review")
    finally:
        if original_draft is None:
            api.delete_draft()
        else:
            api.save_draft(original_draft)


@pytest.mark.parametrize("width", [390, 1600])
def test_dark_cards_and_hero_action_remain_readable(page, width):
    page.set_viewport_size({"width": width, "height": 844 if width <= 700 else 1000})
    page.goto("/?theme=dark")
    card = page.locator(".st-key-practice-1")
    expect(card).to_be_visible()
    action = page.get_by_role("button", name="Start practising", exact=True)
    for control, text in (
        (card, card.locator("strong").first),
        (action, action.locator("p")),
    ):
        colors = [
            text.evaluate("el => getComputedStyle(el).color"),
            control.evaluate("el => getComputedStyle(el).backgroundColor"),
        ]
        luminances = []
        for color in colors:
            channels = [
                float(c) / 255
                for c in color.removeprefix("rgb(").removesuffix(")").split(",")
            ]
            linear = [
                c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                for c in channels
            ]
            luminances.append(
                sum(
                    c * weight
                    for c, weight in zip(linear, (0.2126, 0.7152, 0.0722), strict=True)
                )
            )
        assert (max(luminances) + 0.05) / (min(luminances) + 0.05) >= 4.5
    capture(page, "home-dark")
