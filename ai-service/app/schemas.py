"""The AI service's contract (CLAUDE.md, "AI service contract").

Request bodies forbid unknown fields and strip spaces, so a body of spaces is a
422 and never reaches a model. They never hold the hidden limit or anything
derived from it: the backend decides every offer and sends only its words.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Difficulty = Literal["EASY", "MEDIUM", "HARD"]

# How the counterpart's words react to the user's argument (the backend decides).
Reaction = Literal["MOVED", "HEARD", "HELD", "NONE"]

FINAL_LINE = "This is as far as I can go."


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class HistoryTurn(_Body):
    """One earlier round: what the user said and what the counterpart answered."""

    user: str = Field(min_length=1, max_length=2000)
    counterpart: str = Field(default="", max_length=400)


class ReplyRequest(_Body):
    counterpart: str = Field(min_length=1, max_length=80)
    counterpart_role: str = Field(default="", max_length=80)
    counterpart_traits: list[str] = Field(default_factory=list, max_length=5)
    kind_label: str = Field(min_length=1, max_length=30)
    difficulty: Difficulty
    round_number: int = Field(ge=1, le=10)
    final: bool
    user_message: str = Field(min_length=1, max_length=2000)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=9)
    offers_text: str = Field(min_length=1, max_length=500)
    # MOVED: the user's point made the offer improve this round; HEARD: a
    # relevant point (STRONG or FAIR) that left the offer as it was; HELD: no
    # real reason (WEAK), the offer stays; NONE: no special reaction. The
    # backend omits NONE, so a round-1 body is unchanged.
    reaction: Reaction = "NONE"


class ReplyResponse(BaseModel):
    """The counterpart's reply for this round, in their own voice."""

    # The docstring above is model-facing (the output tool's description).
    message: str = Field(
        min_length=1,
        max_length=400,
        description=(
            "1 or 2 sentences in the first person that state exactly the offer "
            "you were given"
        ),
    )


# --- POST /assess ---

Strength = Literal["STRONG", "FAIR", "WEAK"]
# none: round 1; skipped: nothing left to earn; unavailable: no usable answer
# (the round followed the fixed schedule); invalid: the rating was rejected;
# assessed: a valid rating.
Assessment = Literal["none", "skipped", "unavailable", "invalid", "assessed"]
Basis = Literal["EVIDENCE", "ALTERNATIVE", "TRADE", "VALUE", "NONE"]


class AssessRequest(_Body):
    """The user's latest message in context. Never a hidden limit, a floor or a
    target: only what the user has already seen."""

    counterpart: str = Field(min_length=1, max_length=80)
    counterpart_role: str = Field(default="", max_length=80)
    counterpart_traits: list[str] = Field(default_factory=list, max_length=5)
    kind_label: str = Field(min_length=1, max_length=30)
    difficulty: Difficulty
    round_number: int = Field(ge=2, le=10)  # round 1 is never assessed
    user_message: str = Field(min_length=1, max_length=2000)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=9)
    # The counterpart's offers from the previous round, as the user saw them.
    offers_on_table: str = Field(min_length=1, max_length=500)


class AssessOutput(BaseModel):
    """How strong the user's latest argument is, and what it rests on."""

    # The docstring and descriptions are model-facing (the output tool).
    strength: Strength = Field(
        description=(
            "STRONG: a specific, relevant reason this counterpart would find hard "
            "to ignore, new in this conversation; FAIR: a relevant reason that is "
            "vague, generic or only partly new; WEAK: no reason, or a repeat"
        )
    )
    basis: Basis = Field(
        description=(
            "EVIDENCE: facts, data, results; ALTERNATIVE: another offer or walking "
            "away; TRADE: gives something in exchange; VALUE: what the user brings, "
            "without hard evidence; NONE: no reason (then strength is WEAK)"
        )
    )


# --- POST /feedback ---

Direction = Literal["MORE", "LESS"]
Verdict = Literal["REACHED_TARGET", "MAXED_OUT", "LEFT_ON_TABLE", "NO_DEAL"]
Outcome = Literal["DEAL", "NO_DEAL"]

# What the user's message mainly does (CLAUDE.md, "Tactic"); the model reads
# these definitions in the feedback instructions.
TACTICS = {
    "ANCHOR": "names a number for what they want",
    "JUSTIFY": "gives a reason or evidence",
    "QUESTION": "asks about the other side's needs or limits",
    "TRADE": "offers something in exchange or links two items",
    "CONCEDE": "moves their own ask toward the other side",
    "ALTERNATIVE": "mentions another option or walking away",
    "ACCEPT": "agrees to the offer",
    "OTHER": "none of these",
}
Tactic = Literal[
    "ANCHOR",
    "JUSTIFY",
    "QUESTION",
    "TRADE",
    "CONCEDE",
    "ALTERNATIVE",
    "ACCEPT",
    "OTHER",
]

Line = Annotated[str, Field(min_length=1, max_length=200)]


class FeedbackItem(_Body):
    """One item with its numbers already formatted ("18,000", "12 days")."""

    name: str = Field(min_length=1, max_length=60)
    direction: Direction
    now_text: str = Field(min_length=1, max_length=60)
    floor_text: str = Field(min_length=1, max_length=60)
    target_text: str = Field(min_length=1, max_length=60)
    agreed_text: str = Field(default="", max_length=60)  # "" for NO_DEAL
    verdict: Verdict


class FeedbackArgument(_Body):
    text: str = Field(min_length=1, max_length=300)
    main: bool


class FeedbackRound(_Body):
    number: int = Field(ge=1, le=10)
    user_message: str = Field(min_length=1, max_length=2000)
    # "" for a round saved before offers existed.
    counterpart_message: str = Field(default="", max_length=400)
    offers_text: str = Field(default="", max_length=500)
    # What happened when the backend tried to rate this round's argument;
    # "unavailable" (the offer followed the fixed schedule) when not sent, as
    # for a body from before assessments existed.
    assessment: Assessment = "unavailable"
    # The rating (null unless assessment is "assessed"), and whether it made
    # the counterpart improve its offer this round.
    argument_strength: Strength | None = None
    moved: bool = False


class FeedbackRequest(_Body):
    counterpart: str = Field(min_length=1, max_length=80)
    kind_label: str = Field(min_length=1, max_length=30)
    difficulty: Difficulty
    outcome: Outcome
    items: list[FeedbackItem] = Field(min_length=1, max_length=6)
    arguments: list[FeedbackArgument] = Field(default_factory=list, max_length=10)
    rounds: list[FeedbackRound] = Field(min_length=1, max_length=10)


class RoundNote(BaseModel):
    """What the user's message in one round mainly did, and a short note on it."""

    number: int = Field(ge=1, le=10, description="the round's number, as given")
    tactic: Tactic
    note: str = Field(
        min_length=1,
        max_length=200,
        description="one sentence to the user (second person) about this message",
    )


class FeedbackOutput(BaseModel):
    """A coach's review of one practice try, round by round."""

    # The docstring above is model-facing (the output tool's description).
    rounds: list[RoundNote] = Field(
        min_length=1,
        max_length=10,
        description="one entry per round of the transcript, same numbers, same order",
    )
    strengths: list[Line] = Field(
        min_length=1, max_length=3, description="1 to 3 things that worked"
    )
    missed: list[Line] = Field(
        default_factory=list,
        max_length=3,
        description="0 to 3 things they could have tried",
    )
    next_try: str = Field(
        min_length=1,
        max_length=300,
        description="one concrete suggestion for the next try",
    )


class FeedbackResponse(FeedbackOutput):
    """The /feedback answer: the model's review plus the model that wrote it."""

    model: str  # added by the service, never written by the model
