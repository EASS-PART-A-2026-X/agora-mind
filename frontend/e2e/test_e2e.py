"""Negotiation and profile flows through the real app in a real browser.

It runs only against the e2e stack, which has a throwaway database and its own
ports, so test data never reaches your negotiations. From the repo root:
    docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml up --build -d
then from frontend/:
    uv run pytest e2e --base-url http://localhost:8601
and afterwards, from the repo root:
    docker compose -p agora-e2e down -v

Every run still uses its own title and deletes what it created, so several
runs against one e2e stack don't see each other's data. Labels and messages
are the UI contract in CLAUDE.md. Waiting is done by web-first expect() only: no sleeps.
"""

import re
import uuid
from urllib.parse import urlparse

import pytest
from playwright.sync_api import Page, expect

# pytest-base-url (pulled in by pytest-playwright) defines its session fixture
# in a way pytest 9.2 deprecates; filterwarnings = ["error"] would make that
# third-party warning fail the run. Ignore exactly that one.
pytestmark = pytest.mark.filterwarnings(
    "ignore:Session-scoped fixtures defined as instance methods"
    ":pytest.PytestRemovedIn10Warning"
)

E2E_PORT = 8601  # compose.e2e.yaml; the default stack (8501) holds real data


@pytest.fixture(autouse=True)
def only_the_e2e_stack(base_url: str | None) -> None:
    """Refuse to run against anything but the e2e stack."""
    if urlparse(base_url or "").port != E2E_PORT:
        pytest.fail(
            f"The browser test runs only against the e2e stack on port {E2E_PORT} "
            f"(got --base-url {base_url!r}). Start it with: docker compose -p "
            "agora-e2e -f compose.yaml -f compose.e2e.yaml up --build -d",
            pytrace=False,
        )


COUNTERPART = "the client"
LEAD = "My portfolio has three sites in their industry."
BACKUP = "An eight-week deadline means turning down other work."
TYPED = "Could we meet at 1,400 a day?"
BRANCHED = "My rate for this is 1,500, and here is why."


def button(page: Page, name: str):
    return page.get_by_role("button", name=name, exact=True)


def pill(page: Page, name: str):
    """Single-choice pills are radios (role "radio" in a radiogroup)."""
    return page.get_by_role("radio", name=name, exact=True)


def text(page: Page, words: str):
    return page.get_by_text(words, exact=True)


def answer(page: Page, words: str, next_question: str) -> None:
    """Type an answer in the set-up chat and wait for the next question."""
    box = page.get_by_placeholder("Type your answer…")
    box.fill(words)
    box.press("Enter")
    expect(text(page, next_question)).to_be_visible()


def choose(page: Page, option: str, next_question: str) -> None:
    pill(page, option).click()
    expect(text(page, next_question)).to_be_visible()


def add_argument(page: Page, words: str) -> None:
    """Add one argument, then wait for its own row: a notice from the last
    save can still be on screen while the page reruns."""
    button(page, "New argument").click()
    form = page.get_by_test_id("stForm").filter(has=page.get_by_label("Your argument"))
    expect(form.get_by_label("Your argument")).to_be_visible()
    expect(button(page, "New argument")).to_have_count(0)
    form.get_by_label("Your argument").fill(words)
    form.get_by_role("button", name="Add argument", exact=True).click()
    expect(text(page, words)).to_be_visible()
    expect(form.get_by_role("button", name="Add argument", exact=True)).to_have_count(0)
    expect(button(page, "New argument")).to_be_visible()


def open_try(page: Page, number: int) -> None:
    page.get_by_role("button", name=re.compile(rf"^Try {number} · ")).click()


def enter_practice(page: Page) -> None:
    intro = page.locator(".st-key-box-practice-intro")
    expect(intro.get_by_role("heading", name="Before you start")).to_be_visible()
    art = intro.locator(".practice-art")
    expect(art).to_be_visible()
    expect(art).to_have_js_property("complete", True)
    assert art.evaluate("image => image.naturalWidth > 0")
    expect(page.get_by_test_id("stChatInput")).to_have_count(0)
    intro.get_by_role("button", name="Enter practice chat").click()
    expect(intro).to_have_count(0)


def test_negotiation_round_trip(page: Page) -> None:
    title = f"E2E rate talk {uuid.uuid4().hex[:6]}"  # unique: the database persists
    hard = f"{title} (Hard)"
    page.goto("/")
    sidebar = page.get_by_test_id("stSidebar")
    expect(sidebar.get_by_text("Agora Mind")).to_be_visible()

    # 1. Set up the negotiation through the chat, with a floor. Every answer
    # is kept as a draft, which the sidebar shows.
    sidebar.get_by_role("button", name="New negotiation").click()
    expect(text(page, "Let's set this up together. What are you negotiating? "
                "Give it a short name, like 'Raise talk' or 'Tutoring price'."
                )).to_be_visible()  # fmt: skip
    answer(page, title, "Who's on the other side?")
    expect(sidebar.get_by_role("button", name=f"Draft: {title}")).to_be_visible()
    answer(page, COUNTERPART, "What kind of negotiation is it?")
    item_question = (
        "What exactly are you trying to agree on? For example a price, a salary, "
        "an hourly rate, days off."
    )
    choose(page, "Freelance", item_question)
    expect(pill(page, "Hourly rate")).to_be_visible()  # suggestions by kind
    answer(page, "Day rate", "What kind of number is it?")
    choose(page, "Money (a price, a salary)", "Is a higher number better for you?")
    choose(page, "Higher is better (like a salary)", "What is it now?")
    answer(page, "1,000", "And the number you're aiming for?")
    floor_question = (
        "One more, and it's the one most people skip: what's the least you'd "
        "accept? Below it, you'd rather walk away."
    )
    answer(page, "1.5k", floor_question)
    answer(page, "1200", "Anything else on the table?")

    # Change an earlier answer with its pencil: the editor opens prefilled, and
    # since the floor still lies between the new start and the target, nothing
    # else is asked again.
    pencil = page.locator(".st-key-setup_change_start_1").get_by_role(
        "button", name="Change this answer"
    )
    pencil.click()
    editor = page.get_by_label("Change this answer")
    expect(editor).to_have_value("1,000")
    editor.fill("1,100")
    button(page, "Save").click()
    expect(text(page, "1,100")).to_be_visible()
    expect(text(page, "Anything else on the table?")).to_have_count(1)

    choose(page, "That's it", "When is the real conversation?")
    pill(page, "No date yet").click()

    # 2. Create: the try starts at once, with the coach's tip; the draft is gone.
    button(page, "Create and start practising").click()
    expect(
        text(
            page,
            f"Created “{title}”. New try started. Your first message opens the "
            "conversation.",
        )
    ).to_be_visible()
    enter_practice(page)
    expect(text(page, f"Try 1 · with {COUNTERPART} · Medium")).to_be_visible()
    expect(
        text(
            page,
            "Tip: use Manage saved arguments to turn your own points into "
            "quick replies.",
        )
    ).to_be_visible()
    expect(sidebar.get_by_role("button", name=re.compile(r"^Draft: "))).to_have_count(0)

    # 3. The room: the readiness steps, each with its why. The level is
    # locked now that a try exists, so practise at Hard as a copy.
    button(page, "← The room").click()
    expect(text(page, "The negotiation room")).to_be_visible()
    steps = page.locator(".st-key-room-steps")
    for words, why in (
        ("Set a date", "Pick a date for the real conversation."),
        ("Add talking points", "Save something you want to say in practice."),
        ("Send a practice message", "Try an opening and see their reply."),
        ("Reach a deal you can accept", "Finish with terms that meet your limits."),
    ):
        expect(steps.get_by_text(words)).to_be_visible()
        expect(steps.get_by_text(why, exact=True)).to_be_visible()
    expect(steps.get_by_text("0 of 4 ready")).to_be_visible()
    expect(text(page, "Practice level")).to_be_visible()
    expect(text(page, "Locked so your tries stay comparable.")).to_be_visible()
    button(page, "Edit").click()
    editor = page.get_by_role("dialog", name="Edit negotiation")
    expect(editor.get_by_label("Target", exact=True)).to_be_disabled()
    expect(editor.get_by_text("Practice settings", exact=True)).to_be_visible()
    expect(editor.get_by_text("How do they negotiate?", exact=True)).to_have_count(0)
    expect(editor.get_by_text("Other side, date and notes", exact=True)).to_be_visible()
    editor.get_by_role("button", name="Make an editable copy").click()
    copy_title = f"{title} (Medium)"
    copy_form = editor.get_by_test_id("stForm").filter(
        has=page.locator(f'input[aria-label="Title"][value="{copy_title}"]')
    )
    expect(copy_form.get_by_label("Title", exact=True)).to_have_value(copy_title)
    target = copy_form.get_by_label("Target", exact=True)
    expect(target).to_be_enabled()
    target.fill("1600")
    copy_form.get_by_role("button", name="Save changes").click()
    expect(editor).to_have_count(0)
    numbers = page.locator('[class*="st-key-box-numbers-"]')
    expect(numbers.get_by_text("1,600", exact=True)).to_be_visible()

    button(page, "Delete negotiation").click()
    page.get_by_role("dialog").get_by_role(
        "button", name="Delete permanently", exact=True
    ).click()
    expect(text(page, f"Deleted “{title} (Medium)”.")).to_be_visible()
    sidebar.get_by_role("button", name=title, exact=True).click()
    expect(numbers.get_by_text("1,500", exact=True)).to_be_visible()
    button(page, "Practise at another level").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("radio", name="Hard", exact=True).click()
    dialog.get_by_role("button", name="Make the copy", exact=True).click()
    expect(text(page, f"Created “{hard}”.")).to_be_visible()
    expect(page.get_by_role("heading", name=hard)).to_be_visible()
    expect(pill(page, "Hard")).to_be_checked()  # no tries yet: still changeable

    # 4. Start in the new room and add two arguments from inside practice.
    expect(text(page, "Your arguments")).to_have_count(0)
    start = button(page, "Start practice chat")
    band = page.locator(".st-key-room-practice").bounding_box()
    action = start.bounding_box()
    assert band and action
    assert action["height"] >= 56
    assert abs(band["x"] + band["width"] / 2 - action["x"] - action["width"] / 2) < 4
    start.click()
    enter_practice(page)
    expect(text(page, f"Try 1 · with {COUNTERPART} · Hard")).to_be_visible()
    expect(
        text(page, "Send your first message below to start the negotiation.")
    ).to_be_visible()
    button(page, "Appearance").click()
    pill(page, "Dark").click()
    expect(page.locator(".stApp")).to_have_css("background-color", "rgb(37, 33, 57)")
    button(page, "Appearance").click()
    draft = button(page, "Use this draft")
    expect(draft).to_be_visible()
    assert draft.bounding_box()["height"] >= 44
    draft.click()
    composer = page.get_by_placeholder(f"Your reply to {COUNTERPART}…")
    expect(composer).to_have_value("Could we agree on Day rate of 1,500?")
    surface = page.get_by_test_id("stChatInput").locator(":scope > div").first
    expect(surface).to_have_css("background-color", "rgb(42, 36, 57)")
    expect(composer).to_have_css("color", "rgb(245, 239, 252)")
    expect(page.get_by_role("img", name="0 of 10 rounds used")).to_be_visible()
    expect(pill(page, "Ask for my target")).to_be_visible()
    page.get_by_text("Manage saved arguments", exact=True).click()
    add_argument(page, LEAD)
    add_argument(page, BACKUP)

    # 5. Practise with a saved argument and a typed message.
    pill(page, LEAD).click()
    expect(text(page, "Round 2")).to_be_visible()
    reply = page.get_by_placeholder(f"Your reply to {COUNTERPART}…")
    reply.fill(TYPED)
    reply.press("Enter")
    expect(text(page, "Round 3")).to_be_visible()
    expect(page.get_by_text("Show the track")).to_be_visible()

    # 6. Reload: the conversation comes from the backend, not the browser.
    page.reload()
    enter_practice(page)
    expect(pill(page, LEAD)).to_have_count(0)
    expect(text(page, LEAD).first).to_be_visible()
    expect(text(page, TYPED)).to_be_visible()
    expect(
        text(
            page,
            "My starting offer is Day rate 1,100. What would make this work for you?",
        )
    ).to_be_visible()

    # 7. Branch from round 1 with a different answer: Try 2 opens.
    button(page, "Try a different answer here").first.click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Your new answer for round 1").fill(BRANCHED)
    dialog.get_by_role("button", name="Branch from here", exact=True).click()
    expect(text(page, "New try branched from Try 1 at round 1.")).to_be_visible()
    enter_practice(page)
    expect(text(page, f"Try 2 · with {COUNTERPART} · Hard")).to_be_visible()

    # 8. Accept in the first try and see where their line was.
    button(page, "← The room").click()
    open_try(page, 1)
    enter_practice(page)
    expect(text(page, f"Try 1 · with {COUNTERPART} · Hard")).to_be_visible()
    button(page, "Accept this offer").click()
    expect(text(page, "You accepted the offer.")).to_be_visible()
    expect(text(page, "Revealed: where their line was")).to_be_visible()
    button(page, "Back to the conversation").click()
    button(page, "Find a message").click()
    link = page.get_by_role("link", name="Go to round 2")
    expect(link).to_be_visible()
    anchor = link.get_attribute("href")
    link.click()
    expect(page).to_have_url(re.compile(re.escape(anchor) + "$"))
    expect(page.locator(anchor)).to_be_in_viewport()

    # 9. Back to the copy's room by clicking its whole card on the Overview:
    # both tries are there, and practising and the deal count as steps.
    sidebar.get_by_role("button", name="Overview").click()
    card = button(page, f"Open {hard}")
    card.focus()  # the card is a real, keyboard-focusable button
    card.press("Enter")
    expect(text(page, "The negotiation room")).to_be_visible()
    expect(steps.get_by_text("2 of 4 ready")).to_be_visible()
    completed = steps.locator('[class*="st-key-step-done-"]')
    expect(completed).to_have_count(2)
    expect(completed.first.get_by_text("Done", exact=True)).to_be_visible()
    expect(text(page, "Locked so your tries stay comparable.")).to_be_visible()
    expect(page.get_by_role("button", name=re.compile(r"^Try 1 · "))).to_be_visible()
    expect(button(page, "Try 2 · in progress, round 2")).to_be_visible()

    # 10. Delete the copy from Overview, including both tries and their branch.
    sidebar.get_by_role("button", name="Overview").click()
    copy_card = page.locator('.st-key-next-up, [class*="st-key-card-"]').filter(
        has=button(page, f"Open {hard}")
    )
    remove = copy_card.get_by_role("button", name="Delete negotiation", exact=True)
    remove.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text(hard, exact=True)).to_be_visible()
    dialog.get_by_role("button", name="Cancel", exact=True).click()
    expect(dialog).to_have_count(0)
    expect(remove).to_be_visible()
    remove.click()
    dialog.get_by_role("button", name="Delete permanently", exact=True).click()
    expect(text(page, f"Deleted “{hard}”.")).to_be_visible()
    expect(sidebar.get_by_role("button", name=hard, exact=True)).to_have_count(0)

    # 11. And the original: its first try (no rounds) is walked away from and
    # deleted, then the negotiation.
    sidebar.get_by_role("button", name=title, exact=True).click()
    expect(text(page, "The negotiation room")).to_be_visible()
    button(page, "Try 1 · in progress, round 1").click()
    enter_practice(page)
    button(page, "Walk away").click()
    expect(text(page, "You walked away.")).to_be_visible()
    button(page, "Delete this try").click()
    deletion = page.get_by_role("dialog", name="Delete this try?")
    expect(deletion).to_be_visible()
    deletion.get_by_role("button", name="Cancel", exact=True).click()
    expect(deletion).to_have_count(0)
    expect(page.get_by_role("heading", name="No deal this time.")).to_be_visible()
    button(page, "Delete this try").click()
    deletion.get_by_role("button", name="Delete permanently", exact=True).click()
    expect(text(page, "Deleted Try 1.")).to_be_visible()
    entry = sidebar.locator('[class*="st-key-nav-entry-"]').filter(
        has=button(page, title)
    )
    remove_from_sidebar = entry.get_by_role("button", name="Delete", exact=True)
    remove_from_sidebar.click()
    sidebar_dialog = page.get_by_role("dialog", name="Delete negotiation?")
    expect(sidebar_dialog.get_by_text(title, exact=True)).to_be_visible()
    sidebar_dialog.get_by_role("button", name="Cancel", exact=True).click()
    expect(sidebar_dialog).to_have_count(0)
    expect(entry).to_be_visible()
    remove_from_sidebar.click()
    sidebar_dialog.get_by_role("button", name="Delete permanently", exact=True).click()
    expect(text(page, f"Deleted “{title}”.")).to_be_visible()
    expect(sidebar.get_by_role("button", name=title, exact=True)).to_have_count(0)

    sidebar.get_by_role("button", name="New negotiation").click()
    expect(page.get_by_role("heading", name="New negotiation")).to_be_visible()
    button(page, "Discard").click()
    page.get_by_role("dialog", name="Discard this set-up?").get_by_role(
        "button", name="Discard", exact=True
    ).click()
    notice = page.get_by_test_id("stAlertContainer").filter(
        has_text="Set-up discarded."
    )
    expect(notice).to_have_css("background-color", "rgb(36, 69, 53)")
    expect(notice.get_by_text("Set-up discarded.")).to_have_css(
        "color", "rgb(245, 239, 252)"
    )


def test_coach_feedback_on_a_closed_try(page: Page) -> None:
    """EX3: one round, walk away, and the offline coach reviews it. The try is
    deleted afterwards, so the example is left as it was."""
    page.goto("/")
    sidebar = page.get_by_test_id("stSidebar")
    sidebar.get_by_role("button", name="Buying a used car", exact=True).click()
    button(page, "Start practice chat").click()
    enter_practice(page)
    composer = page.get_by_test_id("stChatInput").locator("textarea")
    composer.fill("What price range do you have in mind?")
    composer.press("Enter")
    expect(text(page, "Round 2")).to_be_visible()

    button(page, "Walk away").click()
    expect(text(page, "You walked away.")).to_be_visible()
    card = page.locator('[class*="st-key-feedback-"]')
    expect(card.get_by_text("Coach feedback", exact=True)).to_be_visible()
    card.get_by_role("button", name="Get feedback", exact=True).click()
    expect(card.get_by_text(re.compile(r"^Round 1 · "))).to_be_visible()
    # The offline coach's rules: a message ending in "?" with no number.
    expect(card.get_by_text("Round 1 · Asked a question", exact=True)).to_be_visible()
    expect(card.get_by_text("What worked", exact=True)).to_be_visible()
    expect(button(page, "Write it again")).to_be_visible()

    # While the page reruns, the previous run's button can still be on screen.
    remove = button(page, "Delete this try")
    expect(remove).to_have_count(1)
    remove.click()
    page.get_by_role("dialog", name="Delete this try?").get_by_role(
        "button", name="Delete permanently", exact=True
    ).click()
    expect(page.get_by_text(re.compile(r"^Deleted Try \d+\.$"))).to_be_visible()


def test_a_strong_argument_moves_them(page: Page) -> None:
    """Earned concessions: on the EASY example, a round-2 message the offline
    assessor rates STRONG (an alternative, in at least 12 words) always earns a
    step, and the Outcome says so. The try is deleted afterwards."""
    page.goto("/")
    sidebar = page.get_by_test_id("stSidebar")
    sidebar.get_by_role("button", name="Buying a used car", exact=True).click()
    button(page, "Start practice chat").click()
    enter_practice(page)
    composer = page.get_by_test_id("stChatInput").locator("textarea")
    composer.fill("Hello, I'm interested in the car.")
    composer.press("Enter")
    expect(text(page, "Round 2")).to_be_visible()
    composer.fill(
        "I have a competing offer from another seller with a better price, "
        "so I need you to move closer to it."
    )
    composer.press("Enter")
    expect(text(page, "Round 3")).to_be_visible()

    button(page, "Accept this offer").click()
    expect(text(page, "You accepted the offer.")).to_be_visible()
    expect(text(page, "Your arguments moved them in 1 of 1 rounds.")).to_be_visible()

    remove = button(page, "Delete this try")
    expect(remove).to_have_count(1)
    remove.click()
    page.get_by_role("dialog", name="Delete this try?").get_by_role(
        "button", name="Delete permanently", exact=True
    ).click()
    expect(page.get_by_text(re.compile(r"^Deleted Try \d+\.$"))).to_be_visible()


def test_profile_avatar_selection_and_persistence(page: Page) -> None:
    page.set_viewport_size({"width": 800, "height": 800})
    page.goto("/")
    profile = page.locator(".st-key-profile_menu").get_by_test_id("stPopoverButton")
    expect(profile).to_be_visible()
    bounds = profile.bounding_box()
    assert bounds is not None
    chevron = {"x": bounds["width"] - 18, "y": bounds["height"] / 2}
    grid = page.locator(".st-key-profile-tiles")
    for visible in (True, False, True):
        profile.click(position=chevron)
        expect(profile).to_have_attribute("aria-expanded", str(visible).lower())
    expect(grid).to_have_css("border-top-width", "1px")
    assert grid.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    expect(grid.get_by_role("button")).to_have_count(2)
    expect(
        grid.get_by_role("button", name="Avatar 1 (selected)", exact=True)
    ).to_be_visible()
    expect(grid.get_by_role("button", name="Avatar 2", exact=True)).to_be_visible()
    expect(page.get_by_test_id("stFileUploader")).to_have_count(0)
    expect(page.get_by_text("Selected avatar:", exact=False)).to_have_count(0)

    grid.get_by_role("button", name="Avatar 2", exact=True).click()
    expect(profile.locator("img")).to_have_attribute(
        "src", "/app/static/avatars/avatar-woman.webp"
    )
    page.reload()
    expect(profile.locator("img")).to_have_attribute(
        "src", "/app/static/avatars/avatar-woman.webp"
    )
    profile.click()
    expect(
        grid.get_by_role("button", name="Avatar 2 (selected)", exact=True)
    ).to_be_visible()
    grid.get_by_role("button", name="Avatar 1", exact=True).click()
    expect(profile.locator("img")).to_have_attribute(
        "src", "/app/static/avatars/avatar-man.webp"
    )


def test_appearance_changes_home_and_survives_navigation(page: Page) -> None:
    page.goto("/")
    hero = page.locator(".st-key-overview-header")
    app = page.locator(".stApp")
    brand = page.locator(".st-key-logo")
    art = page.locator(".scenario-art")
    expect(page).to_have_title("Agora Mind")
    expect(hero).to_have_css("background-image", re.compile(r"olive-hills\.webp"))
    expect(art).to_have_attribute("src", re.compile(r"practice-desk\.webp$"))
    expect(app).to_have_css("background-color", "rgb(248, 245, 239)")

    appearance = button(page, "Appearance")
    appearance.click()
    modes = page.get_by_role("radiogroup", name="Color mode")
    expect(modes.get_by_role("radio")).to_have_count(2)
    pill(page, "Dark").click()
    expect(app).to_have_css("background-color", "rgb(37, 33, 57)")
    expect(hero).to_have_css("background-image", re.compile(r"moonlit-sanctuary\.webp"))
    expect(art).to_have_attribute("src", re.compile(r"practice-desk-rain\.webp$"))
    expect(brand.locator("img")).to_have_attribute(
        "src", re.compile(r"mark-dark\.svg$")
    )
    expect(brand.get_by_text("Agora Mind", exact=True)).to_have_css(
        "color", "rgb(245, 239, 252)"
    )
    expect(page.get_by_text("Home background", exact=True)).to_have_count(0)

    sidebar = page.get_by_test_id("stSidebar")
    page.keyboard.press("Escape")
    sidebar.get_by_role("button", name="Annual salary review", exact=True).click()
    expect(page).to_have_url(re.compile(r"theme=dark"))
    expect(button(page, "Start practice chat")).to_be_visible()
    button(page, "Overview").click()
    expect(page).to_have_url(re.compile(r"/\?theme=dark$"))
    expect(hero).to_be_visible()
    page.reload()
    expect(hero).to_have_css("background-image", re.compile(r"moonlit-sanctuary\.webp"))

    appearance.click()
    pill(page, "Light").click()
    expect(app).to_have_css("background-color", "rgb(248, 245, 239)")
    expect(brand.locator("img")).to_have_attribute("src", re.compile(r"/mark\.svg$"))
    expect(hero).to_have_css("background-image", re.compile(r"olive-hills\.webp"))


def test_mobile_dark_editor_keeps_terms_readable_and_save_visible(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/?theme=dark")
    rail = button(page, "Expand sidebar")
    expect(rail).to_be_visible()
    expect(rail).to_have_css("position", "fixed")
    assert rail.bounding_box()["width"] >= 44
    rail.click()
    collapse = button(page, "Collapse sidebar")
    expect(collapse).to_be_visible()
    collapse.click()
    expect(rail).to_be_visible()
    hero = page.locator(".st-key-overview-header")
    start_from_home = hero.get_by_role(
        "button", name=re.compile(r"^Start practising · .+")
    )
    expect(start_from_home).to_be_in_viewport()
    expect(hero.get_by_text("How it works", exact=True)).to_be_in_viewport()
    expect(hero.get_by_text("1. Choose a scenario", exact=True)).to_be_hidden()
    card = button(page, "Open Website redesign quote")
    card.focus()
    card.press("Enter")

    start = button(page, "Start practice chat")
    expect(start).to_be_in_viewport()
    expect(button(page, "Delete negotiation")).to_be_in_viewport()
    assert start.bounding_box()["height"] >= 44
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    button(page, "Edit").click()
    editor = page.get_by_role("dialog", name="Edit negotiation")
    heading = editor.get_by_role("heading", name="Practice settings")
    expect(heading).to_be_visible()
    contrast = heading.evaluate(r"""
        el => {
            const luminance = color => {
                const rgb = color.match(/\d+/g).slice(0, 3).map(x => Number(x) / 255)
                    .map(x => x < 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4);
                return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
            };
            const fg = getComputedStyle(el).color;
            const bg = getComputedStyle(el.closest('[role="dialog"]')).backgroundColor;
            const [low, high] = [luminance(fg), luminance(bg)].sort((a, b) => a - b);
            return (high + 0.05) / (low + 0.05);
        }
    """)
    assert contrast >= 4.5
    expect(editor.get_by_role("tab", name="1. Hourly rate")).to_have_attribute(
        "aria-selected", "true"
    )
    editor.get_by_role("tab", name="2. Payment terms").click()
    panel = editor.get_by_role("tabpanel", name="2. Payment terms")
    expect(panel.get_by_label("Target", exact=True)).to_have_value("30.00")
    expect(editor.get_by_role("tabpanel", name="1. Hourly rate")).to_be_hidden()
    panel.get_by_label("Target", exact=True).scroll_into_view_if_needed()
    save = editor.get_by_role("button", name="Save changes")
    expect(save).to_be_in_viewport()
    save.click()
    expect(editor).to_have_count(0)
    expect(start).to_be_visible()
    expect(page.get_by_text("Nothing to change yet.")).to_have_count(0)
