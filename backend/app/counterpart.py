"""The counterpart's rules. Pure functions: no database, no global randomness.

The scripted counterpart replies when AI_SERVICE_URL is empty (a failed AI
call is an error, not a fallback: app.ai_client). It can
acknowledge a range question and concedes on a fixed schedule: round 1 offers
the start value, and the offer moves in equal steps until it reaches the hidden
limit at round ROUNDS_TO_LIMIT.

Earned concessions: the schedule is a ladder of steps, not a clock. Round 1
offers the start value; from round 2 each round either climbs one step or
stays where it is (`counterpart_offer`, at step 1 + the climbs so far). The AI
service rates the user's argument (STRONG, FAIR or WEAK), and `decide_move`
turns that rating, the difficulty and a deterministic roll (`move_roll`, a
hash of the scenario, the round and the words) into "moved or not". A round
climbs when it moved them, or when the AI service could not be reached
(`climbed`), so an outage follows the old schedule. So an argument can only
bring the offer to the hidden limit sooner, never past it.
"""

import hashlib
import math
import re
from enum import StrEnum

from app.limits import UNIT_STEPS
from app.models import Assessment, Difficulty, Direction, Strength, Unit, format_value

__all__ = [
    "MOVE_CHANCE",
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
    "scripted_message",
    "scripted_offer",
]


class Reaction(StrEnum):
    """How the counterpart's words react to the argument (sent to /reply)."""

    MOVED = "MOVED"  # the argument moved them: the offer climbed this round
    HEARD = "HEARD"  # assessed STRONG or FAIR, not moved: the offer stays
    HELD = "HELD"  # assessed WEAK: the offer stays
    NONE = "NONE"  # round 1, skipped, unavailable or invalid


# The chance that an argument of this strength moves the counterpart one step.
MOVE_CHANCE: dict[Strength, dict[Difficulty, float]] = {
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

ROUNDS_TO_LIMIT: dict[Difficulty, int] = {
    Difficulty.EASY: 4,
    Difficulty.MEDIUM: 6,
    Difficulty.HARD: 8,
}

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

    f = min(1, (round_number - 1) / (ROUNDS_TO_LIMIT[difficulty] - 1)) and the
    offer is start + f * (limit - start), snapped to the unit's step grid
    toward start. So it is never better for the user than the limit, never worse
    than start, and never gets worse from one round to the next. Round 1 is
    exactly start; round ROUNDS_TO_LIMIT and later are exactly the limit.
    """
    if round_number < 1:
        raise ValueError("round_number starts at 1")
    direction = Direction(direction)
    fraction = min(1.0, (round_number - 1) / (ROUNDS_TO_LIMIT[difficulty] - 1))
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
    """A round climbs one step when its argument moved them, or when the AI
    service could not be reached (then it follows the old schedule)."""
    return moved or Assessment(assessment) is Assessment.unavailable


def normalized_message(text: str) -> str:
    """Casefold, "’" to "'", whitespace runs to one space, stripped.

    The same as `normalized` in ai-service/app/offline.py.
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


# --- wording ---

OPENING = "My starting offer is {offers}. What change are you proposing, and why?"
RANGE_REPLY = "I can offer {offers} right now. What number would work for you?"
CONCEDING = (
    "I hear you, and I can move a little. My offer is {offers}.",
    "Fair point. Let me meet you partway: {offers}.",
    "You are making a case. Here is a better offer: {offers}.",
)
HOLDING = (
    "I am stretching here, but I can do this: {offers}.",
    "That is hard for me. I can still adjust slightly: {offers}.",
)
FINAL = "My offer is {offers}. This is as far as I can go."
MOVED_REPLY = "Fair point. I can improve my offer to {offers}."
HEARD_REPLY = "I hear your point, but my offer stays at {offers}."
HELD_REPLY = "I need more than that to move. My offer stays at {offers}."


def scripted_message(
    round_number: int,
    at_limit: bool,
    counterpart: str,
    offers_text: str,
    user_message: str = "",
    *,
    reaction: Reaction = Reaction.NONE,
) -> str:
    """One or two English sentences, chosen by round number.

    Round 1 opens, rounds 2 to 4 concede, later rounds hold firm, and once
    every offer is final the reply says "This is as far as I can go." The
    final template comes first, then the range question, then the reaction
    (MOVED, HEARD or HELD), then the round number. The templates never mention a
    limit. `counterpart` is the scenario's
    counterpart as the user describes it ("my manager"); the counterpart speaks
    in the first person, so the fixed templates do not use it. It is part of
    the signature so the EX3 AI service gets the same inputs.
    """
    del counterpart  # see the docstring
    if round_number < 1:
        raise ValueError("round_number starts at 1")
    if at_limit:
        template = FINAL
    elif re.search(r"\b(?:range|budget)\b[^?]*\?", user_message, flags=re.IGNORECASE):
        template = RANGE_REPLY
    elif reaction == Reaction.MOVED:
        template = MOVED_REPLY
    elif reaction == Reaction.HEARD:
        template = HEARD_REPLY
    elif reaction == Reaction.HELD:
        template = HELD_REPLY
    elif round_number == 1:
        template = OPENING
    elif round_number <= 4:
        template = CONCEDING[(round_number - 2) % len(CONCEDING)]
    else:
        template = HOLDING[(round_number - 5) % len(HOLDING)]
    return template.format(offers=offers_text)


def format_offers(offers: list[tuple]) -> str:
    """[(name, unit, value), ...] -> "Price 61,000, Warranty months 1".

    A tuple may carry the item's unit_label fourth, for a CUSTOM unit:
    ("Coaching", Unit.CUSTOM, 3, "sessions") -> "Coaching 3 sessions".
    """
    return ", ".join(
        f"{name} {format_value(value, unit, *label)}"
        for name, unit, value, *label in offers
    )
