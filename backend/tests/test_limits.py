import random

import pytest

from app.limits import (
    FRACTION_RANGES,
    UNIT_STEPS,
    generate_limit,
    is_better_or_equal,
    item_verdict,
)
from app.models import Difficulty, Direction, ItemVerdict, Unit

MORE, LESS = Direction.MORE, Direction.LESS


class FixedRandom(random.Random):
    """A Random whose uniform() always returns the same fraction."""

    def __init__(self, fraction: float) -> None:
        super().__init__(0)
        self.fraction = fraction

    def uniform(self, a: float, b: float) -> float:
        return self.fraction


# --- is_better_or_equal ---


@pytest.mark.parametrize(
    ("a", "b", "direction", "expected"),
    [
        (110, 100, MORE, True),
        (100, 100, MORE, True),
        (90, 100, MORE, False),
        (90, 100, LESS, True),
        (100, 100, LESS, True),
        (110, 100, LESS, False),
    ],
)
def test_is_better_or_equal(a, b, direction, expected) -> None:
    assert is_better_or_equal(a, b, direction) is expected


# --- generate_limit ---

# (start, target) pairs per direction, with gaps large enough to see the fraction.
PAIRS = {MORE: (10_000.0, 14_000.0), LESS: (14_000.0, 10_000.0)}
# PERCENT values are at most 100; this gap keeps every difficulty inside 0..100.
PERCENT_PAIRS = {MORE: (10.0, 40.0), LESS: (40.0, 10.0)}


@pytest.mark.parametrize("direction", [MORE, LESS])
@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_same_seed_gives_same_limit(direction, difficulty) -> None:
    start, target = PAIRS[direction]
    args = (start, target, direction, difficulty, Unit.CURRENCY)
    first = [generate_limit(*args, random.Random(seed)) for seed in range(20)]
    again = [generate_limit(*args, random.Random(seed)) for seed in range(20)]
    assert first == again


@pytest.mark.parametrize(
    ("start", "target", "direction", "difficulty", "unit", "expected"),
    [
        (10_000, 14_000, MORE, Difficulty.MEDIUM, Unit.CURRENCY, [12570, 13100, 13120]),
        (14_000, 10_000, LESS, Difficulty.HARD, Unit.DAYS, [12609.5, 11996, 11981]),
    ],
)
def test_seeded_limits_are_pinned(
    start, target, direction, difficulty, unit, expected
) -> None:
    """Exact values for seed 2026, so a change in the formula shows up here."""
    rng = random.Random(2026)
    limits = [
        generate_limit(start, target, direction, difficulty, unit, rng)
        for _ in range(3)
    ]
    assert limits == expected


@pytest.mark.parametrize("direction", [MORE, LESS])
@pytest.mark.parametrize("difficulty", list(Difficulty))
@pytest.mark.parametrize("unit", list(Unit))
def test_limit_within_fraction_range_on_grid_and_better_than_start(
    direction, difficulty, unit
) -> None:
    start, target = (PERCENT_PAIRS if unit is Unit.PERCENT else PAIRS)[direction]
    low, high = FRACTION_RANGES[difficulty]
    step = UNIT_STEPS[unit]
    lo_raw = start + low * (target - start)
    hi_raw = start + high * (target - start)
    bound_a, bound_b = sorted((lo_raw, hi_raw))
    for seed in range(200):
        limit = generate_limit(
            start, target, direction, difficulty, unit, random.Random(seed)
        )
        assert bound_a - step / 2 <= limit <= bound_b + step / 2
        assert limit / step == round(limit / step)
        assert limit != start
        assert is_better_or_equal(limit, start, direction)


@pytest.mark.parametrize(
    ("start", "target", "direction", "unit", "fraction", "expected"),
    [
        # Plain rounding to each unit's step.
        (100, 200, MORE, Unit.CURRENCY, 0.6, 160.0),
        (100, 200, MORE, Unit.CURRENCY, 0.63, 160.0),
        (100, 200, MORE, Unit.CURRENCY, 0.66, 170.0),
        (20, 25, MORE, Unit.DAYS, 0.6, 23.0),
        (20, 25, MORE, Unit.DAYS, 0.7, 23.5),
        (40, 30, LESS, Unit.HOURS, 0.33, 36.5),
        (10, 5, LESS, Unit.PERCENT, 0.3, 8.5),
        (1, 5, MORE, Unit.COUNT, 0.6, 3.0),
        # Rounding lands on start -> one step toward target.
        (1000, 1004, MORE, Unit.CURRENCY, 0.3, 1010.0),
        (1000, 996, LESS, Unit.CURRENCY, 0.3, 990.0),
        (3, 4, MORE, Unit.COUNT, 0.3, 4.0),
        (4, 3, LESS, Unit.COUNT, 0.3, 3.0),
        (10, 10.5, MORE, Unit.DAYS, 0.4, 10.5),
        (10.5, 10, LESS, Unit.DAYS, 0.4, 10.0),
        # Rounding lands below start (MORE) / above start (LESS) -> one step on.
        (1001, 1003, MORE, Unit.CURRENCY, 0.3, 1010.0),
        (999, 997, LESS, Unit.CURRENCY, 0.3, 990.0),
        # EASY can go past target.
        (100, 200, MORE, Unit.CURRENCY, 1.2, 220.0),
        (200, 100, LESS, Unit.CURRENCY, 1.2, 80.0),
        # PERCENT never above 100, even when the fraction overshoots target 100.
        (90, 100, MORE, Unit.PERCENT, 1.25, 100.0),
        (0, 100, MORE, Unit.PERCENT, 1.2, 100.0),
        (99.5, 100, MORE, Unit.PERCENT, 1.25, 100.0),
        (0, 90, MORE, Unit.PERCENT, 1.25, 100.0),
        (0, 50, MORE, Unit.PERCENT, 1.25, 62.5),
        # Never below 0, even when the fraction overshoots a target near 0.
        (100, 0, LESS, Unit.CURRENCY, 1.25, 0.0),
        (2, 0, LESS, Unit.DAYS, 1.2, 0.0),
    ],
)
def test_limit_rounding_edges(start, target, direction, unit, fraction, expected):
    limit = generate_limit(
        start, target, direction, Difficulty.HARD, unit, FixedRandom(fraction)
    )
    assert limit == expected
    assert limit != start
    assert is_better_or_equal(limit, start, direction)


@pytest.mark.parametrize("direction", [MORE, LESS])
@pytest.mark.parametrize("unit", list(Unit))
def test_tiny_gaps_never_round_onto_or_behind_start(direction, unit) -> None:
    step = UNIT_STEPS[unit]
    for start in (0.0, 0.3, 1.0, 7.0, 99.5, 1001.0, 1005.0):
        if direction is LESS:
            start += step  # LESS needs room above 0 for the target
        for gap in (0.01, step / 4, step / 2, step):
            target = start + gap if direction is MORE else start - gap
            if unit is Unit.PERCENT and max(start, target) > 100:
                continue  # not a valid PERCENT item
            for difficulty in Difficulty:
                for seed in range(30):
                    limit = generate_limit(
                        start, target, direction, difficulty, unit, random.Random(seed)
                    )
                    assert limit != start
                    assert is_better_or_equal(limit, start, direction)
                    assert limit >= 0


@pytest.mark.parametrize(
    ("start", "target", "direction"),
    [
        (100, 100, MORE),
        (100, 90, MORE),
        (100, 100, LESS),
        (100, 110, LESS),
        (float("nan"), 100, MORE),
        (100, float("inf"), MORE),
    ],
)
def test_generate_limit_rejects_target_not_better(start, target, direction) -> None:
    with pytest.raises(ValueError):
        generate_limit(
            start, target, direction, Difficulty.MEDIUM, Unit.COUNT, random.Random(1)
        )


# --- item_verdict ---

# Per direction: start, target, limit (limit short of target) and named points.
SCALES = {
    MORE: {"start": 100.0, "target": 150.0, "limit": 130.0},
    LESS: {"start": 150.0, "target": 100.0, "limit": 120.0},
}


def _point(direction: Direction, name: str) -> float | None:
    s = SCALES[direction]
    sign = 1 if direction is MORE else -1
    return {
        "none": None,
        "beyond_target": s["target"] + sign * 10,
        "at_target": s["target"],
        "at_limit": s["limit"],
        "between_start_and_limit": s["limit"] - sign * 10,
        "at_start": s["start"],
        "worse_than_start": s["start"] - sign * 10,
    }[name]


@pytest.mark.parametrize("direction", [MORE, LESS])
@pytest.mark.parametrize(
    ("point", "expected"),
    [
        ("none", ItemVerdict.NO_DEAL),
        ("beyond_target", ItemVerdict.REACHED_TARGET),
        ("at_target", ItemVerdict.REACHED_TARGET),
        ("at_limit", ItemVerdict.MAXED_OUT),
        ("between_start_and_limit", ItemVerdict.LEFT_ON_TABLE),
        ("at_start", ItemVerdict.LEFT_ON_TABLE),
        ("worse_than_start", ItemVerdict.LEFT_ON_TABLE),
    ],
)
def test_item_verdict(direction, point, expected) -> None:
    s = SCALES[direction]
    agreed = _point(direction, point)
    verdict = item_verdict(s["start"], s["target"], s["limit"], agreed, direction)
    assert verdict is expected


@pytest.mark.parametrize(
    ("direction", "start", "target", "limit"),
    [(MORE, 100.0, 150.0, 160.0), (LESS, 150.0, 100.0, 90.0)],
)
def test_limit_past_target_agreed_at_limit_counts_as_reached_target(
    direction, start, target, limit
) -> None:
    """REACHED_TARGET is checked before MAXED_OUT."""
    assert item_verdict(start, target, limit, limit, direction) is (
        ItemVerdict.REACHED_TARGET
    )
    assert item_verdict(start, target, limit, target, direction) is (
        ItemVerdict.REACHED_TARGET
    )


@pytest.mark.parametrize(
    ("direction", "start", "target", "limit"),
    [(MORE, 100.0, 150.0, 150.0), (LESS, 150.0, 100.0, 100.0)],
)
def test_limit_equal_to_target_counts_as_reached_target(
    direction, start, target, limit
) -> None:
    assert item_verdict(start, target, limit, limit, direction) is (
        ItemVerdict.REACHED_TARGET
    )


@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_percent_limit_never_above_100(difficulty) -> None:
    for start, target in [(0, 100), (50, 100), (99, 100), (0, 95), (90, 99.5)]:
        for seed in range(100):
            limit = generate_limit(
                start, target, MORE, difficulty, Unit.PERCENT, random.Random(seed)
            )
            assert start < limit <= 100


@pytest.mark.parametrize(
    ("start", "target", "direction"),
    [(10, 100.5, MORE), (100.5, 10, LESS), (14_000, 10_000, LESS)],
)
def test_generate_limit_rejects_percent_above_100(start, target, direction) -> None:
    with pytest.raises(ValueError, match="at most 100"):
        generate_limit(
            start, target, direction, Difficulty.EASY, Unit.PERCENT, random.Random(1)
        )
