"""One negotiation flow through the real app in a real browser.

It runs only against the e2e stack, which has a throwaway database and its own
ports, so test data never reaches your negotiations. From the repo root:
    docker compose -p socratic-e2e -f compose.yaml -f compose.e2e.yaml up --build -d
then from frontend/:
    uv run pytest e2e --base-url http://localhost:8601
and afterwards, from the repo root:
    docker compose -p socratic-e2e down -v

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
            "socratic-e2e -f compose.yaml -f compose.e2e.yaml up --build -d",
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


def add_argument(page: Page, words: str, lead: bool) -> None:
    """Add one argument, then wait for its own row: a notice from the last
    save can still be on screen while the page reruns."""
    button(page, "Add argument").click()
    form = page.get_by_test_id("stForm").filter(has=page.get_by_label("Your argument"))
    expect(form.get_by_label("Your argument")).to_be_visible()
    form.get_by_label("Your argument").fill(words)
    if lead:
        form.get_by_role("radio", name="Main point", exact=True).click()
    form.get_by_role("button", name="Save", exact=True).click()
    expect(text(page, words)).to_be_visible()
    expect(form.get_by_role("button", name="Save", exact=True)).to_have_count(0)


def open_try(page: Page, number: int) -> None:
    page.get_by_role("button", name=re.compile(rf"^Try {number} · ")).click()


def test_negotiation_round_trip(page: Page) -> None:
    title = f"E2E rate talk {uuid.uuid4().hex[:6]}"  # unique: the database persists
    hard = f"{title} (Hard)"
    page.goto("/")
    sidebar = page.get_by_test_id("stSidebar")
    expect(sidebar.get_by_text("socratic-mind")).to_be_visible()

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
    expect(text(page, f"Try 1 · with {COUNTERPART} · Medium")).to_be_visible()
    expect(
        text(
            page,
            "Tip: add your main points in the room, and they'll show up here as "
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
        ("Set a date for the real talk", "A date turns practice into a plan."),
        ("Write your arguments", "Two or three points you want them to hear."),
        ("Practise once", "Say it out loud once before it counts."),
        ("Close a deal above your floor", "Proof you can get what you need."),
    ):
        expect(steps.get_by_text(words)).to_be_visible()
        expect(steps.get_by_text(why, exact=True)).to_be_visible()
    expect(steps.get_by_text("0 of 4 ready")).to_be_visible()
    expect(text(page, "Practice level")).to_be_visible()
    expect(text(page, "Locked so your tries stay comparable.")).to_be_visible()
    button(page, "Practise at another level").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("radio", name="Hard", exact=True).click()
    dialog.get_by_role("button", name="Make the copy", exact=True).click()
    expect(text(page, f"Created “{hard}”.")).to_be_visible()
    expect(page.get_by_role("heading", name=hard)).to_be_visible()
    expect(pill(page, "Hard")).to_be_checked()  # no tries yet: still changeable

    # 4. Two arguments in the copy's room: a main point and a backup point.
    add_argument(page, LEAD, lead=True)
    add_argument(page, BACKUP, lead=False)
    expect(text(page, LEAD)).to_be_visible()
    expect(text(page, BACKUP)).to_be_visible()
    expect(steps.get_by_text("1 of 4 ready")).to_be_visible()  # arguments: done

    # 5. Practise: one argument pill, one typed message.
    button(page, "Start practising").click()
    expect(text(page, f"Try 1 · with {COUNTERPART} · Hard")).to_be_visible()
    note = (
        "Like a real conversation, what you say stays said. Want to try another "
        "way? Branch from any of your messages afterwards."
    )
    expect(page.get_by_test_id("stAlert").get_by_text(note)).to_be_visible()
    pill(page, LEAD).click()
    expect(text(page, "Round 2")).to_be_visible()
    reply = page.get_by_placeholder(f"Your reply to {COUNTERPART}…")
    reply.fill(TYPED)
    reply.press("Enter")
    expect(text(page, "Round 3")).to_be_visible()
    expect(page.get_by_text("Show the track")).to_be_visible()

    # 6. Reload: the conversation comes from the backend, not the browser.
    page.reload()
    # The main point shows twice: in your sent bubble and as its pill.
    expect(text(page, LEAD)).to_have_count(2)
    expect(text(page, TYPED)).to_be_visible()
    expect(
        text(page, "Thanks for raising this. Where I stand today: Day rate 1,100.")
    ).to_be_visible()

    # 7. Branch from round 1 with a different answer: Try 2 opens.
    button(page, "Try a different answer here").first.click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Your new answer for round 1").fill(BRANCHED)
    dialog.get_by_role("button", name="Branch from here", exact=True).click()
    expect(text(page, "New try branched from Try 1 at round 1.")).to_be_visible()
    expect(text(page, f"Try 2 · with {COUNTERPART} · Hard")).to_be_visible()

    # 8. Accept in the first try and see where their line was.
    button(page, "← The room").click()
    open_try(page, 1)
    expect(text(page, f"Try 1 · with {COUNTERPART} · Hard")).to_be_visible()
    button(page, "Accept this offer").click()
    expect(text(page, "You accepted the offer.")).to_be_visible()
    expect(text(page, "Revealed: where their line was")).to_be_visible()

    # 9. Back to the copy's room by clicking its whole card on the Overview:
    # both tries are there, and practising and the deal count as steps.
    sidebar.get_by_role("button", name="Overview").click()
    card = button(page, f"Open {hard}")
    card.focus()  # the card is a real, keyboard-focusable button
    card.press("Enter")
    expect(text(page, "The negotiation room")).to_be_visible()
    expect(steps.get_by_text("2 of 4 ready")).to_be_visible()
    expect(text(page, "Locked so your tries stay comparable.")).to_be_visible()
    expect(page.get_by_role("button", name=re.compile(r"^Try 1 · "))).to_be_visible()
    expect(button(page, "Try 2 · in progress, round 2")).to_be_visible()

    # 10. Clean up the copy: close and delete Try 2, delete Try 1, delete it.
    open_try(page, 2)
    button(page, "Walk away").click()
    expect(text(page, "You walked away.")).to_be_visible()
    button(page, "Delete this try").click()
    expect(text(page, "Deleted Try 2.")).to_be_visible()
    open_try(page, 1)
    expect(text(page, "Revealed: where their line was")).to_be_visible()
    button(page, "Delete this try").click()
    expect(text(page, "Deleted Try 1.")).to_be_visible()
    button(page, "Delete negotiation").click()
    expect(text(page, f"Deleted “{hard}”.")).to_be_visible()
    expect(sidebar.get_by_role("button", name=hard, exact=True)).to_have_count(0)

    # 11. And the original: its first try (no rounds) is walked away from and
    # deleted, then the negotiation.
    sidebar.get_by_role("button", name=title, exact=True).click()
    expect(text(page, "The negotiation room")).to_be_visible()
    button(page, "Try 1 · in progress, round 1").click()
    button(page, "Walk away").click()
    expect(text(page, "You walked away.")).to_be_visible()
    button(page, "Delete this try").click()
    expect(text(page, "Deleted Try 1.")).to_be_visible()
    button(page, "Delete negotiation").click()
    expect(text(page, f"Deleted “{title}”.")).to_be_visible()
    expect(sidebar.get_by_role("button", name=title, exact=True)).to_have_count(0)
