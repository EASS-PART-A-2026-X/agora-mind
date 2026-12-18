import random
import re

import pytest

from app.counterpart import (
    CONCEDING,
    FINAL,
    HEARD_REPLY,
    HELD_REPLY,
    HOLDING,
    MOVE_CHANCE,
    MOVED_REPLY,
    OPENING,
    ROUNDS_TO_LIMIT,
    Assessment,
    Reaction,
    Strength,
    climbed,
    counterpart_offer,
    decide_move,
    format_offers,
    format_value,
    move_roll,
    normalized_message,
    reaction_for,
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


# --- earned concessions ---


def test_move_chance_table() -> None:
    assert MOVE_CHANCE == {
        Strength.STRONG: {
            Difficulty.EASY: 1.0,
            Difficulty.MEDIUM: 0.7,
            Difficulty.HARD: 0.35,
        },
        Strength.FAIR: {
            Difficulty.EASY: 0.5,
            Difficulty.MEDIUM: 0.2,
            Difficulty.HARD: 0.0,
        },
        Strength.WEAK: {
            Difficulty.EASY: 0.0,
            Difficulty.MEDIUM: 0.0,
            Difficulty.HARD: 0.0,
        },
    }


def test_normalized_message() -> None:
    assert normalized_message("  I’m  Fair\n\tPOINT ") == "i'm fair point"


def test_move_roll_is_deterministic_and_in_range() -> None:
    roll = move_roll(3, 2, "My market data says 21,000.")
    assert roll == move_roll(3, 2, "My market data says 21,000.")
    assert 0.0 <= roll < 1.0
    for i in range(500):
        assert 0.0 <= move_roll(i, 2 + i % 9, f"message {i}") < 1.0


def test_move_roll_changes_with_each_input() -> None:
    base = move_roll(3, 2, "fair point")
    assert move_roll(4, 2, "fair point") != base
    assert move_roll(3, 3, "fair point") != base
    assert move_roll(3, 2, "another point") != base


def test_move_roll_ignores_case_and_spacing() -> None:
    assert move_roll(3, 2, "Fair  POINT ") == move_roll(3, 2, "fair point")
    assert move_roll(3, 2, "I’m sure") == move_roll(3, 2, "i'm sure")


@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_weak_and_unassessed_never_move(difficulty) -> None:
    for i in range(200):
        roll = move_roll(1, 2, f"message {i}")
        assert decide_move(Strength.WEAK, difficulty, roll) is False
        assert decide_move(None, difficulty, roll) is False
    assert decide_move(Strength.WEAK, difficulty, 0.0) is False
    assert decide_move(None, difficulty, 0.0) is False


def test_easy_strong_always_moves_and_hard_fair_never_does() -> None:
    for i in range(200):
        roll = move_roll(1, 2, f"message {i}")
        assert decide_move(Strength.STRONG, Difficulty.EASY, roll) is True
        assert decide_move(Strength.FAIR, Difficulty.HARD, roll) is False
    assert decide_move("STRONG", "EASY", 0.999999) is True


@pytest.mark.parametrize(
    ("difficulty", "expected"), [(Difficulty.MEDIUM, 0.7), (Difficulty.HARD, 0.35)]
)
def test_strong_moves_at_about_the_table_rate(difficulty, expected) -> None:
    rolls = [move_roll(7, 2 + i % 9, f"synthetic argument {i}") for i in range(2000)]
    rate = sum(decide_move(Strength.STRONG, difficulty, r) for r in rolls) / 2000
    assert abs(rate - expected) <= 0.05, rate


@pytest.mark.parametrize(
    ("assessment", "moved", "expected"),
    [
        (Assessment.none, False, False),
        (Assessment.skipped, False, False),
        (Assessment.unavailable, False, True),
        (Assessment.invalid, False, False),
        (Assessment.assessed, False, False),
        (Assessment.assessed, True, True),
        ("unavailable", False, True),
    ],
)
def test_climbed(assessment, moved, expected) -> None:
    assert climbed(assessment, moved) is expected


def test_every_round_climbing_is_the_old_schedule() -> None:
    """steps = n - 1 (every round from 2 on climbed) gives scripted_offer at n."""
    for start, limit, direction, unit, difficulty in CASES:
        for n in ROUNDS:
            assert counterpart_offer(
                start, limit, direction, unit, n - 1, difficulty
            ) == scripted_offer(start, limit, direction, unit, n, difficulty)


def test_counterpart_offer_rejects_negative_steps() -> None:
    with pytest.raises(ValueError):
        counterpart_offer(100, 130, Direction.MORE, Unit.CURRENCY, -1, Difficulty.EASY)


def one_case_per_combination() -> list[tuple]:
    seen: dict[tuple, tuple] = {}
    for case in CASES:
        _, _, direction, unit, difficulty = case
        seen.setdefault((unit, direction, difficulty), case)
    return list(seen.values())


def test_every_sequence_of_climbs_keeps_the_offer_safe() -> None:
    """All 2**9 climb patterns over rounds 2..10, for every unit, direction, level."""
    cases = one_case_per_combination()
    assert len(cases) == len(Unit) * len(Direction) * len(Difficulty)
    for start, limit, direction, unit, difficulty in cases:
        for pattern in range(2**9):
            climbs = [False] + [bool(pattern >> i & 1) for i in range(9)]
            steps = 0
            previous = None
            for n, climbs_now in zip(ROUNDS, climbs, strict=True):
                steps += climbs_now
                offer = counterpart_offer(
                    start, limit, direction, unit, steps, difficulty
                )
                if n == 1:
                    assert offer == start
                elif not climbs_now:
                    assert offer == previous
                else:
                    assert better_or_equal(offer, previous, direction)
                assert better_or_equal(limit, offer, direction)
                assert on_grid(offer, unit) or offer == start
                previous = offer


def test_climbing_rounds_to_reach_the_limit() -> None:
    """3 climbs on EASY, 5 on MEDIUM, 7 on HARD."""
    args = (100, 170, Direction.MORE, Unit.CURRENCY)
    for difficulty, needed in (
        (Difficulty.EASY, 3),
        (Difficulty.MEDIUM, 5),
        (Difficulty.HARD, 7),
    ):
        assert counterpart_offer(*args, needed - 1, difficulty) != 170
        assert counterpart_offer(*args, needed, difficulty) == 170


def test_a_round_that_does_not_climb_stays() -> None:
    # MEDIUM 100 -> 130 by step: [100, 100, 110, 110, 120, 130, ...]
    args = (100, 130, Direction.MORE, Unit.CURRENCY)
    assert counterpart_offer(*args, 0, Difficulty.MEDIUM) == 100
    assert counterpart_offer(*args, 2, Difficulty.MEDIUM) == 110
    assert counterpart_offer(*args, 5, Difficulty.MEDIUM) == 130
    assert counterpart_offer(*args, 9, Difficulty.MEDIUM) == 130


@pytest.mark.parametrize(
    ("assessment", "strength", "moved", "expected"),
    [
        (Assessment.assessed, Strength.STRONG, True, Reaction.MOVED),
        (Assessment.assessed, Strength.FAIR, True, Reaction.MOVED),
        (Assessment.assessed, Strength.STRONG, False, Reaction.HEARD),
        (Assessment.assessed, Strength.FAIR, False, Reaction.HEARD),
        (Assessment.assessed, Strength.WEAK, False, Reaction.HELD),
        (Assessment.assessed, None, False, Reaction.NONE),
        (Assessment.none, None, False, Reaction.NONE),
        (Assessment.skipped, None, False, Reaction.NONE),
        (Assessment.unavailable, None, False, Reaction.NONE),
        (Assessment.invalid, None, False, Reaction.NONE),
        ("assessed", "WEAK", False, Reaction.HELD),
    ],
)
def test_reaction_for(assessment, strength, moved, expected) -> None:
    assert reaction_for(assessment, strength, moved) is expected


@pytest.mark.parametrize("template", (MOVED_REPLY, HEARD_REPLY, HELD_REPLY))
def test_reaction_templates_never_mention_the_limit(template) -> None:
    for word in BANNED:
        assert word not in template.lower()


@pytest.mark.parametrize("round_number", ROUNDS)
@pytest.mark.parametrize("reaction", list(Reaction))
@pytest.mark.parametrize("at_limit", [False, True])
def test_message_with_each_reaction(round_number, reaction, at_limit) -> None:
    text = scripted_message(
        round_number, at_limit, "the seller", OFFERS_TEXT, reaction=reaction
    )
    assert OFFERS_TEXT in text
    assert 1 <= sentences(text) <= 2, text
    assert text.isascii()
    for word in BANNED:
        assert word not in text.lower()
    if at_limit:
        assert text == FINAL.format(offers=OFFERS_TEXT)
    elif reaction is Reaction.MOVED:
        assert text == "Fair point. I can improve my offer to " + OFFERS_TEXT + "."
    elif reaction is Reaction.HEARD:
        assert text == "I hear your point, but my offer stays at " + OFFERS_TEXT + "."
    elif reaction is Reaction.HELD:
        assert text == (
            "I need more than that to move. My offer stays at " + OFFERS_TEXT + "."
        )
    else:
        assert text == scripted_message(round_number, at_limit, "x", OFFERS_TEXT)


@pytest.mark.parametrize("reaction", list(Reaction))
def test_range_question_comes_before_the_reaction(reaction) -> None:
    question = "Before we go further, what range do you have in mind?"
    text = scripted_message(
        3, False, "x", "Salary 20,000", user_message=question, reaction=reaction
    )
    assert (
        text == "I can offer Salary 20,000 right now. What number would work for you?"
    )
    final = scripted_message(
        3, True, "x", "Salary 20,000", user_message=question, reaction=reaction
    )
    assert final == FINAL.format(offers="Salary 20,000")
