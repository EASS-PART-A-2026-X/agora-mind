"""The counterpart's rules. Pure functions: no database, no global randomness.

The counterpart's words come only from the AI service (app.ai_client): there
is no scripted reply any more (online-only, 25 Dec 2026). What stays here is
the offer ladder: round 1 offers the start value, and the offer moves toward
the hidden limit as rounds climb.

Earned concessions (revised 26 Dec 2026, after Roni's transcript showed the
old ladder moving in identical ~1,030 steps every round): a round earns
steps, not a fixed step. A STRONG argument earns two steps, a FAIR one earns
one, a WEAK one none — so a strong argument moves the offer visibly further
than a fair one. And the steps themselves are not equal: each item's ladder
is split into uneven, deterministic steps (`step_weights`, derived from the
item's own start, limit, direction, unit and difficulty), so consecutive
climbing rounds move by different amounts instead of the same number every
time. Two items in one negotiation have different step patterns, so the
counterpart can give more on one term than on another in the same round.
The ladder still never passes the hidden limit, never gets worse, and stays
on the unit's step grid; it reaches the limit after ROUNDS_TO_LIMIT - 1
steps, sooner when STRONG rounds earn two at a time.
"""

import hashlib
import math
from enum import StrEnum

from app.limits import UNIT_STEPS
from app.models import Assessment, Difficulty, Direction, Strength, Unit, format_value

__all__ = [
    "MOVE_CHANCE",
    "STEPS_EARNED",
    "Assessment",
    "Reaction",
    "Strength",
    "climbed",
    "counterpart_offer",
    "decide_move",
    "format_offers",
    "format_value",
    "move_roll",
    "normalized_message",
    "reaction_for",
    "scripted_offer",
    "step_weights",
    "steps_earned",
]


class Reaction(StrEnum):
    """How the counterpart's words react to the argument (sent to /reply)."""

    MOVED = "MOVED"  # the argument moved them: the offer climbed this round
    HEARD = "HEARD"  # assessed STRONG or FAIR, not moved: the offer stays
    HELD = "HELD"  # assessed WEAK: the offer stays
    NONE = "NONE"  # round 1, skipped, unavailable or invalid


# The chance that an argument of this strength moves the counterpart one step.
# A genuinely STRONG argument always moves them on EASY and MEDIUM, and
# usually on HARD: a concrete, specific reason is a product expectation, not
# a dice roll. FAIR still usually holds on MEDIUM and never moves on HARD.
MOVE_CHANCE: dict[Strength, dict[Difficulty, float]] = {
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

ROUNDS_TO_LIMIT: dict[Difficulty, int] = {
    Difficulty.EASY: 4,
    Difficulty.MEDIUM: 6,
    Difficulty.HARD: 8,
}

# How many ladder steps one climbing round earns, by argument strength: a
# STRONG argument moves the offer twice as far as a FAIR one, a WEAK one
# earns nothing. The dice in decide_move still decides *whether* a round
# moves at all; this decides *how far* when it does.
STEPS_EARNED: dict[Strength, int] = {
    Strength.STRONG: 2,
    Strength.FAIR: 1,
    Strength.WEAK: 0,
}


def steps_earned(strength: Strength | str | None, moved: bool) -> int:
    """Ladder steps earned by one round: 2 for a STRONG argument that moved
    them, 1 for FAIR, 0 otherwise (WEAK, unassessed, or not moved)."""
    if not moved or strength is None:
        return 0
    return STEPS_EARNED[Strength(strength)]


def step_weights(
    start: float,
    limit: float,
    direction: Direction,
    unit: Unit,
    difficulty: Difficulty,
) -> list[float]:
    """The ladder's step sizes, as fractions of one equal step.

    ROUNDS_TO_LIMIT - 1 weights, each between 0.75 and 1.25, normalised to
    sum to the step count — so the ladder still reaches the limit exactly at
    the last step, but the steps are uneven: consecutive climbs move by
    different amounts. Derived from the item's own numbers (a hash, no
    randomness), so the same item always has the same ladder, in every
    attempt and fork, and different items have different ladders.
    """
    count = ROUNDS_TO_LIMIT[Difficulty(difficulty)] - 1
    # Canonical numbers in the key: 500 and 500.0 are the same item, so the
    # ladder must not depend on how the value was spelled when passed in.
    key = (
        f"{float(start):g}|{float(limit):g}|{Direction(direction).value}|"
        f"{Unit(unit).value}|{Difficulty(difficulty).value}"
    )
    raw = []
    for step in range(count):
        digest = hashlib.sha256(f"{key}|step|{step}".encode()).digest()
        raw.append(0.85 + 0.3 * (int.from_bytes(digest[:4], "big") / 2**32))
    total = sum(raw)
    return [weight * count / total for weight in raw]


def _fraction_at(steps: int, weights: list[float]) -> float:
    """Share of the start-to-limit distance covered after `steps` climbs."""
    if steps <= 0:
        return 0.0
    if steps >= len(weights):
        return 1.0
    return sum(weights[:steps]) / sum(weights)


# Absorbs float noise such as 119.99999999999999 when snapping to the grid.
_GRID_EPSILON = 1e-9


def scripted_offer(
    start: float,
    limit: float,
    direction: Direction,
    unit: Unit,
    round_number: int,
    difficulty: Difficulty,
) -> float:
    """The counterpart's offer for one item in one round.

    f is the share of the start-to-limit distance covered after
    (round_number - 1) climbs, from the item's uneven step weights — so
    consecutive rounds move by different amounts, and the offer is start +
    f * (limit - start), snapped to the unit's step grid toward start. So it
    is never better for the user than the limit, never worse than start, and
    never gets worse from one round to the next. Round 1 is exactly start;
    round ROUNDS_TO_LIMIT and later are exactly the limit.
    """
    if round_number < 1:
        raise ValueError("round_number starts at 1")
    direction = Direction(direction)
    weights = step_weights(start, limit, direction, unit, difficulty)
    fraction = _fraction_at(round_number - 1, weights)
    if fraction == 0:
        return float(start)
    if fraction == 1:
        return float(limit)

    raw = start + fraction * (limit - start)
    step = UNIT_STEPS[Unit(unit)]
    if direction is Direction.MORE:
        offer = math.floor(raw / step + _GRID_EPSILON) * step
        offer = min(max(offer, start), limit)
    else:
        offer = math.ceil(raw / step - _GRID_EPSILON) * step
        offer = max(min(offer, start), limit)
    return float(offer)


def counterpart_offer(
    start: float,
    limit: float,
    direction: Direction,
    unit: Unit,
    steps: int,
    difficulty: Difficulty,
) -> float:
    """The offer after `steps` climbing rounds: scripted_offer at 1 + steps.

    Every property of scripted_offer carries over: never past the limit, never
    worse than start, on the grid, and (since steps never decrease within an
    attempt) never worse than the round before. A round that does not climb
    has the same steps, so exactly the previous round's offer. When every
    round from 2 on climbs (steps = round_number - 1), it is the old schedule.
    """
    if steps < 0:
        raise ValueError("steps can't be negative")
    return scripted_offer(start, limit, direction, unit, 1 + steps, difficulty)


def climbed(assessment: Assessment | str, moved: bool) -> bool:
    """A round climbs one step when its argument moved them, or when its
    assessment is "unavailable" — which only rounds saved before offers and
    assessments existed carry, since their offers already followed the old
    schedule. New rounds never get "unavailable" for a missing AI service:
    without it the round is a 503 and nothing is written."""
    return moved or Assessment(assessment) is Assessment.unavailable


def normalized_message(text: str) -> str:
    """Casefold, "’" to "'", whitespace runs to one space, stripped.

    The same as `normalized` in ai-service/app/rules.py.
    """
    return " ".join(text.casefold().replace("’", "'").split())


def move_roll(scenario_id: int, round_number: int, user_message: str) -> float:
    """A number in [0, 1) fixed by the scenario, the round and the words.

    The first 8 bytes of sha256("<scenario_id>|<round_number>|<normalized>")
    as an integer, divided by 2**64. The same words in the same round always
    get the same roll, so a fork that says the same thing gets the same
    reaction.
    """
    key = f"{scenario_id}|{round_number}|{normalized_message(user_message)}"
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def decide_move(
    strength: Strength | str | None, difficulty: Difficulty, roll: float
) -> bool:
    """True when the argument earns one step: roll < MOVE_CHANCE[strength][...].

    None (not assessed) never moves.
    """
    if strength is None:
        return False
    return roll < MOVE_CHANCE[Strength(strength)][Difficulty(difficulty)]


def reaction_for(
    assessment: Assessment | str, strength: Strength | str | None, moved: bool
) -> Reaction:
    """MOVED if it moved; for an assessed round that didn't, HEARD (STRONG or
    FAIR) or HELD (WEAK); anything else (round 1, skipped, unavailable,
    invalid) NONE."""
    if moved:
        return Reaction.MOVED
    if Assessment(assessment) is not Assessment.assessed or strength is None:
        return Reaction.NONE
    if Strength(strength) is Strength.WEAK:
        return Reaction.HELD
    return Reaction.HEARD


def format_offers(offers: list[tuple]) -> str:
    """[(name, unit, value), ...] -> "Price 61,000, Delivery days 3".

    A tuple may carry the item's unit_label fourth, for a CUSTOM unit:
    ("Coaching", Unit.CUSTOM, 3, "sessions") -> "Coaching 3 sessions".
    """
    return ", ".join(
        f"{name} {format_value(value, unit, *label)}"
        for name, unit, value, *label in offers
    )
