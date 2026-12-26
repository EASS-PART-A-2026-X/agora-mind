"""Negotiation flows through the real app in a real browser.

It runs only against the e2e stack, which has a throwaway database and its own
ports, so test data never reaches your negotiations. From the repo root:
    docker compose -p agora-e2e -f compose.yaml -f compose.e2e.yaml \
        -f compose.model.yaml up --build -d --wait
then from frontend/:
    uv run pytest e2e --base-url http://localhost:8601
and afterwards, from the repo root:
    docker compose -p agora-e2e down -v

Every run still uses its own title and deletes what it created, so several
runs against one e2e stack don't see each other's data. Labels and messages
are the UI contract in AGENTS.md. Waiting is done by web-first expect() only: no sleeps.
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
            "agora-e2e -f compose.yaml -f compose.e2e.yaml "
            "-f compose.model.yaml up --build -d --wait",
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
    """Add one argument, then wait for its own row."""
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


def set_up_rate_talk(page: Page, title: str) -> None:
    """The set-up chat for a freelance day-rate negotiation, through the
    review step. No date question: dates were removed from creation."""
    button(page, "Start practising").click()
    expect(text(page, "Let's set this up together. What are you negotiating? "
                "Give it a short name, like 'Raise talk' or 'Tutoring price'."
                )).to_be_visible()  # fmt: skip
    answer(
        page,
        title,
        "Who are you negotiating with? Give their name, and "
        "what their role is — for example, your manager Tom, or Dana the seller.",
    )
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
        "One more, and it's the one most people skip: what's the lowest you'd "
        "accept? Below it, you'd rather walk away."
    )
    answer(page, "1.5k", floor_question)
    answer(page, "1200", "Anything else on the table?")
    choose(
        page,
        "That's it",
        "Here's what you'll walk in with. Change anything in place, then create it.",
    )


def test_negotiation_round_trip(page: Page) -> None:
    title = f"E2E rate talk {uuid.uuid4().hex[:6]}"  # unique: the database persists
    hard = f"{title} (Hard)"
    page.goto("/")

    # 1. Set up the negotiation through the chat, with a floor.
    set_up_rate_talk(page, title)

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

    # 2. Create: "Before you start" picks the difficulty (Medium here), and
    # the try starts from there. No status bar, and no coach's tip any more
    # (round 5: "Manage saved arguments" is already under the quick replies).
    button(page, "Create and start practising").click()
    intro = page.locator(".st-key-box-practice-intro")
    expect(intro.get_by_role("heading", name="Before you start")).to_be_visible()
    expect(pill(page, "Medium · 5 rounds")).to_be_checked()
    expect(text(page, "Created")).to_have_count(0)
    enter_practice(page)
    expect(text(page, f"Try 1 · with {COUNTERPART} · Medium")).to_be_visible()
    expect(
        text(
            page,
            "Tip: use Manage saved arguments to turn your own points into "
            "quick replies.",
        )
    ).to_have_count(0)
    expect(text(page, "Manage saved arguments")).to_be_visible()

    # 3. The room: Edit with tries makes a copy at the same level instead of
    # changing the original; the copy opens in its editor.
    button(page, "← The room").click()
    expect(text(page, "The negotiation room")).to_be_visible()
    button(page, "Edit").click()
    dialog = page.get_by_role("dialog", name="Start a new negotiation from this one")
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name="Start a new negotiation from this one").click()
    copy_title = f"{title} (Medium)"
    editor = page.get_by_role("dialog", name="Edit negotiation")
    expect(editor.get_by_label("Title", exact=True)).to_have_value(copy_title)
    target = editor.get_by_label("Target", exact=True)
    expect(target).to_be_enabled()
    target.fill("1600")
    editor.get_by_role("button", name="Save changes").click()
    expect(editor).to_have_count(0)
    numbers = page.locator('[class*="st-key-box-numbers-"]')
    expect(numbers.get_by_text("1,600", exact=True)).to_be_visible()

    # Delete the copy from its room: no status bar — it is simply gone.
    button(page, "Delete negotiation").click()
    page.get_by_role("dialog").get_by_role(
        "button", name="Delete permanently", exact=True
    ).click()
    expect(page.get_by_role("heading", name=copy_title)).to_have_count(0)
    expect(text(page, f"Deleted “{copy_title}”.")).to_have_count(0)

    # 4. Practise the original at Hard: "Before you start" picks the level,
    # and a different level copies the negotiation instead of changing it.
    button(page, "Start practice chat").click()
    intro = page.locator(".st-key-box-practice-intro")
    expect(intro.get_by_role("heading", name="Before you start")).to_be_visible()
    pill(page, "Hard · 10 rounds").click()
    enter_practice(page)
    expect(text(page, f"Try 1 · with {COUNTERPART} · Hard")).to_be_visible()
    expect(page.get_by_role("heading", name=hard)).to_be_visible()
    expect(
        text(page, "Send your first message below to start the negotiation.")
    ).to_be_visible()
    button(page, "Use this draft").click()
    composer = page.get_by_placeholder(f"Your reply to {COUNTERPART}…")
    expect(composer).to_have_value("Could we agree on Day rate of 1,500?")
    expect(page.get_by_role("img", name="0 of 10 rounds used")).to_be_visible()
    expect(pill(page, "Ask for my target")).to_be_visible()
    page.get_by_text("Manage saved arguments", exact=True).click()
    add_argument(page, LEAD)
    add_argument(page, BACKUP)

    # 5. Practise with a saved argument and a typed message. A pill fills the
    # chat input — it never sends — so Enter sends it.
    pill(page, LEAD).click()
    expect(composer).to_have_value(LEAD)
    composer.press("Enter")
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
    enter_practice(page)
    expect(text(page, f"Try 2 · with {COUNTERPART} · Hard")).to_be_visible()

    # 8. Accept in the first try: the outcome shows the deal, with no
    # revealed line and no "what to take" card.
    button(page, "← The room").click()
    open_try(page, 1)
    enter_practice(page)
    expect(text(page, f"Try 1 · with {COUNTERPART} · Hard")).to_be_visible()
    button(page, "Accept this offer").click()
    expect(text(page, "Try 1 · Deal after 2 rounds")).to_be_visible()
    expect(text(page, "You closed at")).to_be_visible()
    expect(text(page, "REVEALED")).to_have_count(0)
    expect(text(page, "What to take into your next conversation")).to_have_count(0)
    button(page, "Back to the conversation").click()
    # Round 4: the message index is gone — no "Find a message", no
    # "Go to round N" links anywhere in the thread.
    expect(page.get_by_text("Find a message")).to_have_count(0)
    expect(page.get_by_text("Hide message index")).to_have_count(0)
    go_to_round = page.get_by_role("link", name=re.compile(r"Go to round \d+"))
    expect(go_to_round).to_have_count(0)

    # 9. Back to the copy's room by clicking its whole card on the Overview:
    # both tries are there, each labelled with its difficulty.
    button(page, "Home").click()
    card = button(page, f"Open {hard}")
    card.focus()  # the card is a real, keyboard-focusable button
    card.press("Enter")
    expect(text(page, "The negotiation room")).to_be_visible()
    expect(page.get_by_role("button", name=re.compile(r"^Try 1 · "))).to_be_visible()
    expect(button(page, "Try 2 · Hard · in progress, round 2")).to_be_visible()

    # 10. Delete the copy from Overview, including both tries and their branch.
    button(page, "Home").click()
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
    expect(button(page, f"Open {hard}")).to_have_count(0)
    expect(text(page, f"Deleted “{hard}”.")).to_have_count(0)

    # 11. And the original: its first try (no rounds) is walked away from and
    # deleted, then the negotiation.
    button(page, f"Open {title}").click()
    expect(text(page, "The negotiation room")).to_be_visible()
    button(page, "Try 1 · Medium · in progress, round 1").click()
    enter_practice(page)
    button(page, "Walk away").click()
    expect(text(page, "No deal this time.")).to_be_visible()
    button(page, "Delete this try").click()
    deletion = page.get_by_role("dialog", name="Delete this try?")
    expect(deletion).to_be_visible()
    deletion.get_by_role("button", name="Cancel", exact=True).click()
    expect(deletion).to_have_count(0)
    expect(page.get_by_role("heading", name="No deal this time.")).to_be_visible()
    button(page, "Delete this try").click()
    deletion.get_by_role("button", name="Delete permanently", exact=True).click()
    expect(text(page, "Deleted Try 1.")).to_have_count(0)
    button(page, "Delete negotiation").click()
    page.get_by_role("dialog").get_by_role(
        "button", name="Delete permanently", exact=True
    ).click()
    expect(button(page, f"Open {title}")).to_have_count(0)

    # 12. Discard a fresh set-up: no status bar, the Overview simply shows.
    button(page, "My negotiations").click()
    button(page, "New negotiation").click()
    expect(page.get_by_role("heading", name="New negotiation")).to_be_visible()
    button(page, "Discard").click()
    page.get_by_role("dialog", name="Discard this set-up?").get_by_role(
        "button", name="Discard", exact=True
    ).click()
    expect(text(page, "Set-up discarded.")).to_have_count(0)
    expect(text(page, "What do you want to practise?")).to_be_visible()


def test_coach_feedback_on_a_closed_try(page: Page) -> None:
    """EX3: one round, walk away, and the offline coach reviews it. The try is
    deleted afterwards, so the example is left as it was."""
    page.goto("/")
    button(page, "Practise this").first.click()
    button(page, "Start practice chat").click()
    enter_practice(page)
    composer = page.get_by_test_id("stChatInput").locator("textarea")
    composer.fill("What price range do you have in mind?")
    composer.press("Enter")
    expect(text(page, "Round 2")).to_be_visible()

    button(page, "Walk away").click()
    expect(text(page, "No deal this time.")).to_be_visible()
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
    expect(text(page, "Deleted Try")).to_have_count(0)


def test_a_strong_argument_moves_them(page: Page) -> None:
    """Earned concessions: on the EASY example, a round-2 message the offline
    assessor rates STRONG (an alternative, in at least 12 words) always earns a
    step, and the Outcome says so. The try is deleted afterwards."""
    page.goto("/")
    button(page, "Practise this").first.click()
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
    expect(text(page, "Try 1 · Deal after 2 rounds")).to_be_visible()
    expect(text(page, "Your arguments moved them in 1 of 1 rounds.")).to_be_visible()

    remove = button(page, "Delete this try")
    expect(remove).to_have_count(1)
    remove.click()
    page.get_by_role("dialog", name="Delete this try?").get_by_role(
        "button", name="Delete permanently", exact=True
    ).click()
    expect(text(page, "Deleted Try")).to_have_count(0)


def test_mobile_editor_keeps_terms_readable_and_save_visible(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/")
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
