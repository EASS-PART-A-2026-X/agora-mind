"""One flow through the real app in a real browser.

Start the backend (port 8000) and the frontend (port 8501) first, then run:
    uv run pytest e2e --base-url http://localhost:8501
"""

import re
import uuid

import pytest
from playwright.sync_api import Page, expect

# pytest-base-url (pulled in by pytest-playwright) defines its session fixture
# in a way pytest 9.2 deprecates; filterwarnings = ["error"] would make that
# third-party warning fail the run. Ignore exactly that one.
pytestmark = pytest.mark.filterwarnings(
    "ignore:Session-scoped fixtures defined as instance methods"
    ":pytest.PytestRemovedIn10Warning"
)


def open_tab(page: Page, name: str):
    """Click a tab and return its panel, so locators stay inside it."""
    page.get_by_role("tab", name=name, exact=True).click()
    return page.get_by_role("tabpanel", name=name, exact=True)


def test_dilemma_and_session_round_trip(page: Page) -> None:
    title = f"E2E dilemma {uuid.uuid4().hex[:6]}"  # unique: the database persists
    category = "e2e"
    page.goto("/")
    expect(page.get_by_role("heading", name="socratic-mind")).to_be_visible()

    # 1. Add a dilemma. Each edit form also has a "Title", so stay in the panel.
    add = open_tab(page, "Add a dilemma")
    add.get_by_label("Title", exact=True).fill(title)
    add.get_by_label("Prompt", exact=True).fill("Is a test ever finished?")
    add.get_by_label("Category", exact=True).fill(category)
    add.get_by_role("button", name="Add dilemma", exact=True).click()
    expect(page.get_by_text(f"Added {title}.", exact=True)).to_be_visible()

    # 2. Start a session on it.
    start = open_tab(page, "Start a session")
    start.get_by_label("Dilemma", exact=True).click()
    page.get_by_role("option", name=title, exact=True).click()
    start.get_by_label("Your thesis", exact=True).fill("Tests end when they pass.")
    start.get_by_role("button", name="Start session", exact=True).click()
    started = page.get_by_text(re.compile(r"^Started session \d+\.$"))
    expect(started).to_be_visible()
    session_id = re.search(r"\d+", started.inner_text()).group()

    # 3. Reload: what follows comes from the backend, not from browser state.
    page.reload()
    expect(page.get_by_role("heading", name="socratic-mind")).to_be_visible()

    # 4. The session is listed at turn 1.
    sessions = open_tab(page, "Sessions")
    session_label = f"Session {session_id} · {title} · Turn 1 of 3"
    expect(sessions.get_by_text(session_label, exact=True)).to_be_visible()

    # 5. Delete the session through its expander (role "group").
    row = sessions.get_by_role("group").filter(has_text=session_label)
    row.get_by_text(session_label, exact=True).click()  # open it
    row.get_by_role("button", name="Delete session", exact=True).click()
    expect(
        page.get_by_text(f"Deleted session {session_id}.", exact=True)
    ).to_be_visible()
    expect(sessions.get_by_text(session_label, exact=True)).to_have_count(0)

    # 6. Delete the dilemma; it is gone from the list.
    dilemmas = open_tab(page, "Dilemmas")
    dilemma_label = f"{title} · {category}"
    row = dilemmas.get_by_role("group").filter(has_text=dilemma_label)
    row.get_by_text(dilemma_label, exact=True).click()  # open it
    row.get_by_role("button", name="Delete dilemma", exact=True).click()
    expect(page.get_by_text(f"Deleted {title}.", exact=True)).to_be_visible()
    expect(dilemmas.get_by_text(dilemma_label, exact=True)).to_have_count(0)
