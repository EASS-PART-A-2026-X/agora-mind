import random

import pytest

from app.counterpart import (
    MOVE_CHANCE,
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
    scripted_offer,
    step_weights,
    steps_earned,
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
        # MEDIUM: uneven steps from the item's own numbers, snapped to the
        # CURRENCY grid. 106 -> 100, 112 -> 110, 118 -> 110, 124 -> 120.
        (100, 130, Direction.MORE, Unit.CURRENCY, Difficulty.MEDIUM,
         [100, 100, 110, 110, 120, 130, 130, 130, 130, 130]),
        # LESS rounds up (toward start): 488 -> 490, 476 -> 480, 464 -> 470, ...
        (500, 440, Direction.LESS, Unit.CURRENCY, Difficulty.MEDIUM,
         [500, 490, 480, 470, 460, 440, 440, 440, 440, 440]),
        # EASY: uneven steps, limit at round 4. 12 -> 14 -> 15.5 -> 18.
        (12, 18, Direction.MORE, Unit.DAYS, Difficulty.EASY,
         [12, 14, 15.5, 18, 18, 18, 18, 18, 18, 18]),
        # HARD: uneven steps, limit at round 8. 60 -> 58 -> 56 -> 54 -> 52.
        (60, 45, Direction.LESS, Unit.DAYS, Difficulty.HARD,
         [60, 58, 56, 54, 52, 49.5, 47.5, 45, 45, 45]),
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
    text = format_offers([("Price", Unit.CURRENCY, 61000), ("Delivery", Unit.DAYS, 3)])
    assert text == "Price 61,000, Delivery 3 days"


# --- earned concessions ---


def test_move_chance_table() -> None:
    assert MOVE_CHANCE == {
        Strength.STRONG: {
            Difficulty.EASY: 1.0,
            Difficulty.MEDIUM: 1.0,
            Difficulty.HARD: 0.8,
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


def test_medium_strong_always_moves_and_hard_strong_usually_does() -> None:
    # A genuinely STRONG argument is a product expectation, not a dice roll:
    # it always moves the counterpart on MEDIUM, whatever the roll.
    for i in range(200):
        roll = move_roll(1, 2, f"message {i}")
        assert decide_move(Strength.STRONG, Difficulty.MEDIUM, roll) is True
    assert decide_move("STRONG", "MEDIUM", 0.999999) is True
    assert decide_move("STRONG", "HARD", 0.79) is True
    assert decide_move("STRONG", "HARD", 0.81) is False


@pytest.mark.parametrize(
    ("difficulty", "expected"), [(Difficulty.MEDIUM, 1.0), (Difficulty.HARD, 0.8)]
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
    # MEDIUM 100 -> 130 by uneven steps: [100, 100, 110, 110, 120, 130, ...]
    args = (100, 130, Direction.MORE, Unit.CURRENCY)
    assert counterpart_offer(*args, 0, Difficulty.MEDIUM) == 100
    assert counterpart_offer(*args, 2, Difficulty.MEDIUM) == 110
    assert counterpart_offer(*args, 5, Difficulty.MEDIUM) == 130
    assert counterpart_offer(*args, 9, Difficulty.MEDIUM) == 130


def test_step_weights_are_uneven_deterministic_and_sum_to_the_step_count() -> None:
    """The ladder's steps are not equal: consecutive climbs move by
    different amounts, but the same item always has the same ladder, and
    the weights sum to the step count so the limit is reached exactly."""
    for start, limit, direction, unit, difficulty in CASES:
        weights = step_weights(start, limit, direction, unit, difficulty)
        assert len(weights) == ROUNDS_TO_LIMIT[difficulty] - 1
        assert all(0.7 <= w <= 1.4 for w in weights)
        assert abs(sum(weights) - len(weights)) < 1e-9
        assert weights == step_weights(start, limit, direction, unit, difficulty)
        # Uneven: not every step the same size.
        assert len(set(round(w, 6) for w in weights)) > 1


def test_step_weights_differ_between_items() -> None:
    """Two items in one negotiation have different ladders, so the
    counterpart can give more on one term than on another in the same round."""
    first = step_weights(100, 130, Direction.MORE, Unit.CURRENCY, Difficulty.MEDIUM)
    second = step_weights(500, 440, Direction.LESS, Unit.CURRENCY, Difficulty.MEDIUM)
    assert first != second
    # ... and the offers they produce at the same step count differ in kind:
    # the same number of climbs is a different share of each item's range.
    more = counterpart_offer(
        100, 130, Direction.MORE, Unit.CURRENCY, 2, Difficulty.MEDIUM
    )
    less = counterpart_offer(
        500, 440, Direction.LESS, Unit.CURRENCY, 2, Difficulty.MEDIUM
    )
    assert more == 110
    assert less == 480


@pytest.mark.parametrize(
    ("strength", "moved", "expected"),
    [
        (Strength.STRONG, True, 2),
        (Strength.FAIR, True, 1),
        (Strength.WEAK, True, 0),
        (Strength.STRONG, False, 0),
        (Strength.FAIR, False, 0),
        (None, True, 0),
        (None, False, 0),
    ],
)
def test_steps_earned(strength, moved, expected) -> None:
    """A STRONG argument earns two ladder steps, a FAIR one earns one, and
    anything that did not move them earns none."""
    assert steps_earned(strength, moved) == expected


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
