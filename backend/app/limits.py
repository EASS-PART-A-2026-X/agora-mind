"""Hidden limits and verdicts. Pure functions: no database, no global randomness."""

import math
import random

from app.models import (
    Difficulty,
    Direction,
    ItemPublic,
    ItemVerdict,
    ScenarioItem,
    Unit,
)

UNIT_STEPS: dict[Unit, float] = {
    Unit.CURRENCY: 10.0,
    Unit.DAYS: 0.5,
    Unit.HOURS: 0.5,
    Unit.PERCENT: 0.5,
    Unit.COUNT: 1.0,
    Unit.CUSTOM: 1.0,
}

# Fraction of the start-to-target distance the counterpart will concede at most.
FRACTION_RANGES: dict[Difficulty, tuple[float, float]] = {
    Difficulty.EASY: (0.9, 1.25),
    Difficulty.MEDIUM: (0.6, 0.95),
    Difficulty.HARD: (0.3, 0.7),
}


def is_better_or_equal(a: float, b: float, direction: Direction) -> bool:
    """True if `a` is at least as good as `b` for the user."""
    return a >= b if direction is Direction.MORE else a <= b


def above_floor(item: ScenarioItem | ItemPublic, value: float) -> bool:
    """At least as good for the user as the item's walk-away value."""
    return is_better_or_equal(value, item.walk_away_value, Direction(item.direction))


def is_strictly_better(a: float, b: float, direction: Direction) -> bool:
    return not is_better_or_equal(b, a, direction)


def round_to_step(value: float, unit: Unit) -> float:
    step = UNIT_STEPS[unit]
    return float(round(value / step) * step)


def generate_limit(
    start: float,
    target: float,
    direction: Direction,
    difficulty: Difficulty,
    unit: Unit,
    rng: random.Random,
) -> float:
    """The best value the counterpart will accept, on the unit's step grid.

    It is always strictly better for the user than `start`, never below 0, and
    never above 100 for PERCENT.
    """
    if not (math.isfinite(start) and math.isfinite(target)):
        raise ValueError("start and target must be finite")
    if not is_strictly_better(target, start, direction):
        raise ValueError("target must be strictly better than start")
    if unit == Unit.PERCENT and max(start, target) > 100:
        raise ValueError("PERCENT start and target must be at most 100")

    low, high = FRACTION_RANGES[difficulty]
    fraction = rng.uniform(low, high)
    limit = round_to_step(start + fraction * (target - start), unit)

    if not is_strictly_better(limit, start, direction):
        # Rounding moved at most half a step, so one step toward target is enough.
        step = UNIT_STEPS[unit]
        limit += step if direction is Direction.MORE else -step

    # Values are never negative. Only LESS can overshoot below 0 (EASY, target
    # near 0); 0 is on every step grid and still beats start, since start > 0.
    limit = max(limit, 0.0)
    # A percentage never exceeds 100. Only MORE can overshoot above it; 100 is
    # on the grid and still beats start, since start < target <= 100.
    if unit == Unit.PERCENT:
        limit = min(limit, 100.0)
    return limit


def item_verdict(
    start: float,
    target: float,
    limit: float,
    agreed: float | None,
    direction: Direction,
) -> ItemVerdict:
    if agreed is None:
        return ItemVerdict.NO_DEAL
    if is_better_or_equal(agreed, target, direction):
        return ItemVerdict.REACHED_TARGET
    if agreed == limit:
        return ItemVerdict.MAXED_OUT
    return ItemVerdict.LEFT_ON_TABLE
