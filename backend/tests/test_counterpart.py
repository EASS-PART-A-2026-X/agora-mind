import random
import re

import pytest

from app.counterpart import (
    CONCEDING,
    FINAL,
    HOLDING,
    OPENING,
    ROUNDS_TO_LIMIT,
    format_offers,
    format_value,
    scripted_message,
    scripted_offer,
)
from app.limits import UNIT_STEPS, generate_limit
from app.models import MAX_ROUNDS, Difficulty, Direction, Unit

ROUNDS = range(1, MAX_ROUNDS + 1)


def schedule(start, limit, direction, unit, difficulty) -> list[float]:
    return [
        scripted_offer(start, limit, direction, unit, n, difficulty) for n in ROUNDS
    ]


def better_or_equal(a: float, b: float, direction: Direction) -> bool:
    return a >= b if direction is Direction.MORE else a <= b


def on_grid(value: float, unit: Unit) -> bool:
    steps = value / UNIT_STEPS[unit]
    return abs(steps - round(steps)) < 1e-9


# Many (start, limit) pairs as the app makes them: start on the grid, limit from
# generate_limit with a fixed seed, for every unit, direction and difficulty.
def generated_cases() -> list[tuple]:
    rng = random.Random(7)
    cases = []
    for unit in Unit:
        for direction in Direction:
            for difficulty in Difficulty:
                for _ in range(15):
                    step = UNIT_STEPS[unit]
                    high = 100 if unit is Unit.PERCENT else 5000
                    a = rng.randint(0, int(high / step)) * step
                    b = rng.randint(0, int(high / step)) * step
                    if a == b:
                        continue
                    lo, hi = sorted((a, b))
                    start, target = (
                        (lo, hi) if direction is Direction.MORE else (hi, lo)
                    )
                    limit = generate_limit(
                        start, target, direction, difficulty, unit, rng
                    )
                    cases.append((start, limit, direction, unit, difficulty))
    return cases


CASES = generated_cases()


def test_generated_cases_cover_every_combination() -> None:
    """The loops below must not pass by running over an empty or partial list."""
    combos = {
        (unit, direction, difficulty) for _, _, direction, unit, difficulty in CASES
    }
    assert len(combos) == len(Unit) * len(Direction) * len(Difficulty)
    assert len(CASES) > 300


# --- pinned schedules ---


@pytest.mark.parametrize(
    ("start", "limit", "direction", "unit", "difficulty", "expected"),
    [
        # MEDIUM: f = (n - 1) / 5. 106 -> 100, 112 -> 110, 118 -> 110, 124 -> 120.
        (100, 130, Direction.MORE, Unit.CURRENCY, Difficulty.MEDIUM,
         [100, 100, 110, 110, 120, 130, 130, 130, 130, 130]),
        # LESS rounds up (toward start): 488 -> 490, 476 -> 480, 464 -> 470, ...
        (500, 440, Direction.LESS, Unit.CURRENCY, Difficulty.MEDIUM,
         [500, 490, 480, 470, 460, 440, 440, 440, 440, 440]),
        # EASY: f = (n - 1) / 3, limit at round 4.
        (12, 18, Direction.MORE, Unit.DAYS, Difficulty.EASY,
         [12, 14, 16, 18, 18, 18, 18, 18, 18, 18]),
        # HARD: f = (n - 1) / 7, limit at round 8. 60 - 15k/7 rounded up to 0.5.
        (60, 45, Direction.LESS, Unit.DAYS, Difficulty.HARD,
         [60, 58, 56, 54, 51.5, 49.5, 47.5, 45, 45, 45]),
    ],
)  # fmt: skip
def test_pinned_schedules(start, limit, direction, unit, difficulty, expected):
    assert schedule(start, limit, direction, unit, difficulty) == expected


def test_rounds_to_limit_values() -> None:
    assert ROUNDS_TO_LIMIT == {
        Difficulty.EASY: 4,
        Difficulty.MEDIUM: 6,
        Difficulty.HARD: 8,
    }


# --- properties over many generated cases ---


def test_round_1_offers_start() -> None:
    for start, limit, direction, unit, difficulty in CASES:
        assert scripted_offer(start, limit, direction, unit, 1, difficulty) == start


def test_never_beyond_limit_nor_worse_than_start() -> None:
    for start, limit, direction, unit, difficulty in CASES:
        for offer in schedule(start, limit, direction, unit, difficulty):
            assert better_or_equal(limit, offer, direction), (offer, limit)
            assert better_or_equal(offer, start, direction), (offer, start)


def test_reaches_limit_exactly_at_rounds_to_limit() -> None:
    for start, limit, direction, unit, difficulty in CASES:
        offers = schedule(start, limit, direction, unit, difficulty)
        reach = ROUNDS_TO_LIMIT[difficulty]
        assert offers[reach - 1] == limit
        assert all(o == limit for o in offers[reach - 1 :])
        assert all(o != limit for o in offers[: reach - 1])


def test_offers_never_get_worse() -> None:
    for start, limit, direction, unit, difficulty in CASES:
        offers = schedule(start, limit, direction, unit, difficulty)
        for earlier, later in zip(offers, offers[1:], strict=False):
            assert better_or_equal(later, earlier, direction)


def test_offers_are_on_the_unit_grid() -> None:
    for start, limit, direction, unit, difficulty in CASES:
        for offer in schedule(start, limit, direction, unit, difficulty):
            assert on_grid(offer, unit), (offer, unit)


@pytest.mark.parametrize("direction", list(Direction))
def test_start_off_the_grid_is_never_crossed(direction) -> None:
    """A start such as 99.99 is kept until the grid moves past it."""
    start, limit = (99.99, 130.0) if direction is Direction.MORE else (500.01, 440.0)
    offers = schedule(start, limit, direction, Unit.CURRENCY, Difficulty.MEDIUM)
    assert offers[0] == start
    for offer in offers:
        assert better_or_equal(offer, start, direction)
        assert better_or_equal(limit, offer, direction)
    for offer in offers[1:]:
        assert offer == start or on_grid(offer, Unit.CURRENCY)


def test_accepts_plain_strings_from_the_database() -> None:
    assert scripted_offer(500, 440, "LESS", "CURRENCY", 2, Difficulty.MEDIUM) == 490


@pytest.mark.parametrize("round_number", [0, -1])
def test_round_number_starts_at_1(round_number) -> None:
    with pytest.raises(ValueError):
        scripted_offer(
            100, 130, Direction.MORE, Unit.CURRENCY, round_number, Difficulty.EASY
        )
    with pytest.raises(ValueError):
        scripted_message(round_number, False, "the seller", "Price 100")


# --- wording ---

BANNED = ("limit", "hidden", "maximum", "ceiling")
ALL_TEMPLATES = (OPENING, *CONCEDING, *HOLDING, FINAL)
OFFERS_TEXT = "Price 61,000, Warranty months 1"


def sentences(text: str) -> int:
    return len(re.findall(r"[.!?](?:\s|$)", text))


@pytest.mark.parametrize("template", ALL_TEMPLATES)
def test_templates_never_mention_the_limit(template) -> None:
    for word in BANNED:
        assert word not in template.lower()


@pytest.mark.parametrize("round_number", ROUNDS)
@pytest.mark.parametrize("at_limit", [False, True])
def test_message_wording(round_number, at_limit) -> None:
    text = scripted_message(round_number, at_limit, "the seller", OFFERS_TEXT)
    assert OFFERS_TEXT in text
    assert 1 <= sentences(text) <= 2, text
    assert text.isascii()
    for word in BANNED:
        assert word not in text.lower()
    assert ("This is as far as I can go." in text) is at_limit


def test_message_is_chosen_by_round_number() -> None:
    def msg(n: int) -> str:
        return scripted_message(n, False, "my manager", "X")

    assert msg(1) == OPENING.format(offers="X")
    assert [msg(n) for n in (2, 3, 4)] == [t.format(offers="X") for t in CONCEDING]
    assert msg(5) == HOLDING[0].format(offers="X")
    assert msg(6) == HOLDING[1].format(offers="X")
    assert msg(7) == HOLDING[0].format(offers="X")
    assert scripted_message(3, True, "x", "X") == FINAL.format(offers="X")
    # Same inputs, same message: there is no randomness.
    assert msg(4) == msg(4)


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (18000, Unit.CURRENCY, "18,000"),
        (99.99, Unit.CURRENCY, "99.99"),
        (12, Unit.DAYS, "12 days"),
        (1, Unit.DAYS, "1 day"),
        (4.5, Unit.HOURS, "4.5 hours"),
        (7.5, Unit.PERCENT, "7.5%"),
        (3, Unit.COUNT, "3"),
    ],
)
def test_format_value(value, unit, expected) -> None:
    assert format_value(value, unit) == expected


def test_format_offers() -> None:
    text = format_offers([("Price", Unit.CURRENCY, 61000), ("Warranty", Unit.COUNT, 1)])
    assert text == "Price 61,000, Warranty 1"


def test_a_range_question_gets_the_current_offer_and_a_follow_up() -> None:
    text = scripted_message(
        1,
        False,
        "my manager",
        "Salary 20,000",
        user_message="Before we go further, what range do you have in mind?",
    )
    assert (
        text == "I can offer Salary 20,000 right now. What number would work for you?"
    )
