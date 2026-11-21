"""The scripted counterpart. Pure functions: no database, no randomness.

It replies to every round until the AI service exists (EX3), and stays as the
fallback when that service is down. It can acknowledge a range question and
concedes on a fixed schedule: round 1 offers the start value, and the offer moves in
equal steps until it reaches the hidden limit at round ROUNDS_TO_LIMIT.
"""

import math
import re

from app.limits import UNIT_STEPS
from app.models import Difficulty, Direction, Unit, format_value

__all__ = ["format_offers", "format_value", "scripted_message", "scripted_offer"]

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


def scripted_message(
    round_number: int,
    at_limit: bool,
    counterpart: str,
    offers_text: str,
    user_message: str = "",
) -> str:
    """One or two English sentences, chosen by round number.

    Round 1 opens, rounds 2 to 4 concede, later rounds hold firm, and once
    every offer is final the reply says "This is as far as I can go." The
    templates never mention a limit. `counterpart` is the scenario's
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
