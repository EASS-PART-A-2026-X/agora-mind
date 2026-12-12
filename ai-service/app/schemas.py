"""The AI service's contract (CLAUDE.md, "AI service contract").

Request bodies forbid unknown fields and strip spaces, so a body of spaces is a
422 and never reaches a model. They never hold the hidden limit or anything
derived from it: the backend decides every offer and sends only its words.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Difficulty = Literal["EASY", "MEDIUM", "HARD"]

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
