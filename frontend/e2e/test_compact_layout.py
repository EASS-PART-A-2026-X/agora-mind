"""Compact reference frame and persistent, character-free phone negotiations."""

import uuid
from pathlib import Path

import pytest
from playwright.sync_api import expect
from test_responsive_design import capture, navigate

import api

pytestmark = pytest.mark.filterwarnings(
    "ignore:Session-scoped fixtures defined as instance methods"
    ":pytest.PytestRemovedIn10Warning"
)


@pytest.fixture(autouse=True)
def disposable_stack(base_url, monkeypatch):
    if base_url != "http://localhost:8601":
        pytest.fail("Use only agora-e2e at http://localhost:8601")
    monkeypatch.setattr(api, "BACKEND_URL", "http://127.0.0.1:8100")


@pytest.fixture
def open_room(page):
    created = []

    def start(width, count):
        scenario = api.create_scenario(
            title=f"Compact layout {uuid.uuid4().hex[:8]}",
            kind="JOB_TERMS",
            counterpart="my manager",
            difficulty="EASY",
            items=[
                {
                    "name": "Salary" if n == 0 else f"Term {n + 1}",
                    "unit": "CURRENCY" if n == 0 else "COUNT",
                    "direction": "MORE",
                    "start_value": 15000 if n == 0 else n,
                    "target_value": 22000 if n == 0 else n + 4,
                    "walk_away_value": 18000 if n == 0 else n + 2,
                }
                for n in range(count)
            ],
        )
        created.append(scenario["id"])
        page.set_viewport_size(
            {"width": width, "height": 844 if width <= 700 else 1000}
        )
        page.emulate_media(reduced_motion="reduce")
        page.goto("/")
        navigate(page, "My negotiations")
        page.locator(f".st-key-neg-row-{scenario['id']}").get_by_role(
            "button", name="Start", exact=True
        ).click()
        page.get_by_role("button", name="Start practice chat", exact=True).click()
        page.get_by_role("button", name="Enter practice chat", exact=True).click()
        expect(page.get_by_placeholder("Your reply to my manager…")).to_be_enabled()
        return scenario

    yield start
    for sid in created:
        for attempt in reversed(api.list_attempts(sid)):
            api.delete_attempt(attempt["id"])
        api.delete_scenario(sid)


@pytest.mark.parametrize("width", [320, 390, 700])
@pytest.mark.parametrize("count", [1, 6])
def test_phone_keeps_terms_visible_during_scroll_and_keyboard(
    page, open_room, width, count
):
    scenario = open_room(width, count)
    table = page.locator(".st-key-mobile-table")
    expect(table).to_be_in_viewport(ratio=1)
    expect(table.get_by_text("On the table", exact=True)).to_be_visible()
    expect(table.locator(".st-key-mobile-table-first strong")).to_have_text("15,000")
    expect(table.locator(".st-key-mobile-table-goals")).to_be_in_viewport(ratio=1)
    goal, minimum = table.locator(".mobile-goal-line").all()
    goal_box, minimum_box = goal.bounding_box(), minimum.bounding_box()
    assert goal_box["y"] + goal_box["height"] <= minimum_box["y"] + 1
    for line in (goal, minimum):
        label, value = (
            line.locator("span").bounding_box(),
            line.locator("strong").bounding_box(),
        )
        assert abs(label["y"] - value["y"]) < 2
    expect(table.get_by_role("button", name="Accept this offer")).to_have_count(0)
    expect(page.locator(".st-key-counterpart-panel")).to_be_hidden()
    expect(page.locator(".st-key-offer-statue")).to_be_hidden()
    for item in scenario["items"][1:]:
        expect(table.get_by_text(item["name"], exact=True)).to_be_visible()
    page.get_by_text("Help with your opening message", exact=True).click()
    before = table.bounding_box()
    page.mouse.move(width / 2, min(600, before["y"] + before["height"] + 80))
    page.mouse.wheel(0, 650)
    expect(table).to_be_in_viewport(ratio=1)
    assert abs(table.bounding_box()["y"] - before["y"]) < 1
    capture(page, f"phone-table-{count}-terms", reset_scroll=False)
    page.set_viewport_size({"width": width, "height": 500})
    field = page.get_by_placeholder("Your reply to my manager…")
    field.focus()
    expect(table).to_be_in_viewport(ratio=1)
    expect(field).to_be_in_viewport(ratio=1)
    expect(table.locator(".st-key-mobile-table-goals")).to_be_in_viewport(ratio=1)
    page.wait_for_function("""() => {
        const table=document.querySelector('.st-key-mobile-table')
            .getBoundingClientRect();
        const input=document.querySelector('.st-key-reply-lane')
            .getBoundingClientRect();
        return table.bottom + 8 <= input.top;
    }""")
    capture(page, f"phone-keyboard-{count}-terms", reset_scroll=False)


def test_desktop_room_keeps_input_inside_and_omits_placeholder_label(page, open_room):
    open_room(2560, 2)
    room = page.locator(".st-key-conversation-room")
    expect(room).to_be_visible()
    assert room.bounding_box()["width"] <= 842
    expect(page.locator(".st-key-counterpart-placeholder")).to_be_hidden()
    expect(page.locator(".counterpart-bust")).to_be_visible()
    expect(page.locator(".offer-art")).to_be_visible()
    lane = page.locator(".st-key-reply-lane").bounding_box()
    box = room.bounding_box()
    assert lane["x"] > box["x"]
    assert lane["x"] + lane["width"] < box["x"] + box["width"]
    assert lane["y"] + lane["height"] <= box["y"] + box["height"]
    capture(page, "compact-desktop-room")


@pytest.mark.parametrize("width", [1280, 2560])
def test_webkit_paints_explicit_columns(playwright, base_url, width):
    if not Path(playwright.webkit.executable_path).exists():
        pytest.skip("Optional WebKit check: run uv run playwright install webkit")
    with playwright.webkit.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 1000})
        page.goto(base_url)
        expect(page.locator(".hero-athena")).to_be_visible()
        for column in page.locator(".classical-column").all():
            expect(column).to_be_in_viewport(ratio=1)
            expect(column.locator("img")).to_have_js_property("complete", True)
            assert column.locator("img").evaluate("i => i.naturalWidth > 0")
        capture(page, "webkit-frame")
