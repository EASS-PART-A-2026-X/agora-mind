"""Round 3 design fidelity: the practice room's counterpart panel (a bust
for every kind), Aristotle above the offer panel, and the photographic
columns framing the page. Round 4: the initials fallback is gone — every
kind has its own bust (Franklin, Cicero, Plato, Socrates)."""

from pathlib import Path

import pytest
from conftest import (
    SCENARIO,
    attempt,
    has_text,
    htmls,
    item,
    round_,
    run_app,
    texts,
)

CSS = Path(__file__).resolve().parent.parent / "static" / "agora.css"

CAR = {
    **SCENARIO,
    "id": 2,
    "title": "Buying a used car",
    "kind": "PURCHASE",
    "counterpart": "a private seller",
    "counterpart_role": "Private seller",
    "counterpart_traits": ["Patient", "Knows the market"],
    "difficulty": "EASY",
    "meeting_at": None,
    "is_example": True,
    "items": [item(11, 1, "Price", "CURRENCY", "LESS", 62000.0, 54000.0, 58000.0)],
}


@pytest.fixture
def chat(backend):
    """Try 1 (id 12), ACTIVE, two rounds, on the JOB_TERMS fixture scenario."""
    backend.attempts = [
        attempt(
            12,
            [
                round_(201, 12, 1, "Hello.", offers=(18000.0, 12.0)),
                round_(202, 12, 2, "More please.", offers=(18380.0, 12.0)),
            ],
        )
    ]
    return backend


def test_practice_room_shows_franklin_for_job_terms(chat) -> None:
    at = run_app(attempt=12)
    assert not at.exception
    assert any("franklin-bust.webp" in h for h in htmls(at))
    assert has_text(at, "MY MANAGER")
    assert has_text(at, "Team lead")
    assert has_text(at, "Budget-minded")


def test_practice_room_shows_aristotle_above_the_offer(chat) -> None:
    at = run_app(attempt=12)
    assert not at.exception
    assert any("aristotle-bust.webp" in h for h in htmls(at))


@pytest.mark.parametrize(
    ("kind", "bust"),
    [
        ("JOB_TERMS", "franklin-bust.webp"),
        ("PURCHASE", "cicero-bust.webp"),
        ("FREELANCE", "plato-bust.webp"),
        ("OTHER", "socrates-bust.webp"),
    ],
)
def test_practice_room_shows_a_bust_for_every_kind(backend, kind, bust) -> None:
    """Round 4: no imageless panel and no initials fallback — every kind
    has its own classical bust."""
    backend.scenarios = [{**CAR, "kind": kind}]
    backend.attempts = [attempt(12, [], scenario_id=2, max_rounds=3)]
    at = run_app(attempt=12)
    assert not at.exception
    assert any(bust in h for h in htmls(at))
    assert not any(t == "AP" for t in texts(at))


def test_practice_room_shows_the_sellers_role_and_traits(backend) -> None:
    backend.scenarios = [CAR]
    backend.attempts = [attempt(12, [], scenario_id=2, max_rounds=3)]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, "A PRIVATE SELLER")
    assert has_text(at, "Private seller")
    assert has_text(at, "Patient · Knows the market")


def test_columns_are_photographs_not_css_fluting() -> None:
    css = CSS.read_text()
    assert "column-strip.webp" in css
    assert "column-strip-b.webp" in css
    assert "repeating-linear-gradient(90deg, #D8CBB6" not in css
