"""Visual and behavioral regressions from the supplied reference review."""

import uuid

import pytest
from playwright.sync_api import expect
from test_responsive_design import capture, navigate

import api

pytestmark = pytest.mark.filterwarnings(
    "ignore:Session-scoped fixtures defined as instance methods"
    ":pytest.PytestRemovedIn10Warning"
)


@pytest.fixture(autouse=True)
def isolated_stack(base_url, monkeypatch):
    if base_url != "http://localhost:8601":
        pytest.fail("Use only the disposable agora-e2e stack on localhost:8601")
    monkeypatch.setattr(api, "BACKEND_URL", "http://127.0.0.1:8100")


def contained(inner, outer):
    assert inner["x"] >= outer["x"] - 1
    assert inner["y"] >= outer["y"] - 1
    assert inner["x"] + inner["width"] <= outer["x"] + outer["width"] + 1
    assert inner["y"] + inner["height"] <= outer["y"] + outer["height"] + 1


def settled(page):
    expect(page.get_by_test_id("stApp")).to_have_attribute(
        "data-test-script-state", "notRunning"
    )
    expect(page.locator('[data-stale="true"]')).to_have_count(0)


@pytest.mark.parametrize("width", [1100, 1600, 2560, 3440])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_wide_artwork_and_gold_action(page, width, theme):
    page.set_viewport_size({"width": width, "height": 1000})
    page.goto(f"/?theme={theme}")
    hero = page.locator(".st-key-overview-header")
    statue = hero.locator(".hero-athena")
    expect(statue).to_be_visible()
    capture(page, f"home-{theme}")
    assert hero.bounding_box()["width"] <= 1001
    assert page.locator(".st-key-top-nav").bounding_box()["width"] <= 841
    contained(statue.bounding_box(), hero.bounding_box())
    assert statue.evaluate("el => getComputedStyle(el).objectFit") == "contain"
    assert "?v=" in statue.get_attribute("src")
    frame = page.locator("#agora-architecture")
    expect(frame).to_be_visible()
    assert frame.bounding_box()["width"] <= 1181
    assert int(frame.evaluate("e => getComputedStyle(e).zIndex")) > 99
    for column in frame.locator(".classical-column").all():
        expect(column).to_be_in_viewport(ratio=1)
        assert column.bounding_box()["width"] >= 120
        source = column.locator("img")
        assert "corinthian-column.webp?v=" in source.get_attribute("src")
        assert source.evaluate("i => i.complete && i.naturalWidth > 0")
    action = page.get_by_role("button", name="Start practising", exact=True)
    for interaction in (action.hover, action.focus):
        interaction()
        page.wait_for_function("""() => {
            const b=document.querySelector('.st-key-overview_practise button');
            return getComputedStyle(b).backgroundColor === 'rgb(219, 188, 128)';
        }""")
        assert action.locator("p").evaluate("p => getComputedStyle(p).color") == (
            "rgb(20, 18, 16)"
        )
    hero.locator("h1").hover()
    for anchor in page.locator('[data-testid="stHeaderActionElements"]').all():
        expect(anchor).to_be_hidden()


@pytest.mark.parametrize("width", [390, 1600])
def test_setup_removal_navigation_and_classical_summary(page, width):
    original_draft = api.get_draft()
    created_id = None
    title = f"Visual review {uuid.uuid4().hex[:8]}"
    example = min(
        (
            s
            for s in api.list_scenarios()
            if s["is_example"] and s["kind"] == "JOB_TERMS"
        ),
        key=lambda s: s["id"],
    )
    try:
        page.set_viewport_size({"width": width, "height": 1000 if width > 700 else 844})
        page.goto("/")
        page.get_by_role("button", name="Start practising", exact=True).click()
        expect(page.get_by_role("heading", name="New negotiation")).to_be_visible()
        capture(page, "setup")
        contained(
            page.locator(".setup-statue").bounding_box(),
            page.locator(".st-key-setup-heading").bounding_box(),
        )
        # Leaving an actual creation asks, including before its first answer.
        navigate(page, "My negotiations")
        expect(page.get_by_role("dialog")).to_be_visible()
        page.get_by_role("button", name="Yes, leave", exact=True).click()
        expect(page.get_by_role("heading", name="My negotiations")).to_be_visible()
        expect(page.get_by_role("dialog")).to_have_count(0)
        settled(page)
        page.get_by_role("button", name="New negotiation", exact=True).click()
        expect(page.get_by_role("heading", name="New negotiation")).to_be_visible()
        settled(page)
        page.get_by_role("button", name="Ask for a raise", exact=True).click()
        expect(page.get_by_label("Title", exact=True)).to_have_value(example["title"])
        settled(page)
        expect(page.get_by_test_id("stChatInput")).to_have_count(0)
        page.get_by_label("Title", exact=True).fill(title)
        page.get_by_label("Title", exact=True).press("Tab")
        expect(page.get_by_label("Title", exact=True)).to_have_value(title)
        settled(page)
        page.get_by_text("Remove a term", exact=True).click()
        removed = example["items"][-1]["name"]
        remove = page.get_by_role("button", name=f"Remove {removed}", exact=True)
        remove.click()
        expect(remove).to_have_count(0)
        settled(page)
        assert len(api.get_draft()["answers"]["items"]) == len(example["items"]) - 1
        page.get_by_role("button", name="Undo", exact=True).click()
        expect(remove).to_have_count(1)
        settled(page)
        assert len(api.get_draft()["answers"]["items"]) == len(example["items"])
        remove.click()
        expect(remove).to_have_count(0)
        settled(page)
        # Keep the form's real scroll position before clicking Create. A
        # forced jump to the header can race the grid's viewport update.
        capture(page, "draft-review", reset_scroll=False)
        settled(page)
        page.get_by_role(
            "button", name="Create and start practising", exact=True
        ).click()
        expect(page.get_by_role("heading", name="Before you start")).to_be_visible()
        created = next(s for s in api.list_scenarios() if s["title"] == title)
        created_id = created["id"]
        assert [i["name"] for i in created["items"]] == [
            i["name"] for i in example["items"][:-1]
        ]
        # Creation state left in this session must never guard the home page.
        navigate(page, "Home")
        navigate(page, "My negotiations")
        expect(page.get_by_role("dialog")).to_have_count(0)
        attempt = api.create_attempt(created_id)
        api.close_attempt(attempt["id"], "NO_DEAL")
        navigate(page, "Home")
        navigate(page, "My negotiations")
        page.locator(f".st-key-neg-row-{created_id}").get_by_role(
            "button", name="See review", exact=True
        ).click()
        expect(page.get_by_role("heading", name="No deal this time.")).to_be_visible()
        capture(page, "classical-summary")
        contained(
            page.locator(".result-statue").bounding_box(),
            page.locator(".st-key-result-heading").bounding_box(),
        )
    finally:
        # Also find the record if an assertion immediately after creation failed.
        for scenario in api.list_scenarios():
            if scenario["id"] == created_id or scenario["title"] == title:
                for attempt in reversed(api.list_attempts(scenario["id"])):
                    api.delete_attempt(attempt["id"])
                api.delete_scenario(scenario["id"])
        if original_draft is None:
            api.delete_draft()
        else:
            api.save_draft(original_draft)
