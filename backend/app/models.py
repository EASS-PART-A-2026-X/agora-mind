from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    PositiveInt,
    StringConstraints,
    computed_field,
    model_validator,
)
from pydantic import Field as PydanticField
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import Field, SQLModel

MAX_ITEMS = 6
MAX_ROUNDS = 10


def utc_now() -> datetime:
    return datetime.now(UTC)


# --- Enums ---


class ScenarioKind(StrEnum):
    JOB_TERMS = "JOB_TERMS"
    PURCHASE = "PURCHASE"
    FREELANCE = "FREELANCE"


class Difficulty(StrEnum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class Unit(StrEnum):
    CURRENCY = "CURRENCY"
    DAYS = "DAYS"
    HOURS = "HOURS"
    PERCENT = "PERCENT"
    COUNT = "COUNT"


class Direction(StrEnum):
    """MORE: the user wants a higher value (salary). LESS: a lower one (price)."""

    MORE = "MORE"
    LESS = "LESS"


class AttemptStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DEAL = "DEAL"
    NO_DEAL = "NO_DEAL"


class ItemVerdict(StrEnum):
    REACHED_TARGET = "REACHED_TARGET"
    MAXED_OUT = "MAXED_OUT"
    LEFT_ON_TABLE = "LEFT_ON_TABLE"
    NO_DEAL = "NO_DEAL"


# --- Database tables (never returned directly; see the Public schemas) ---


class Scenario(SQLModel, table=True):
    __tablename__ = "scenarios"

    id: int | None = Field(default=None, primary_key=True)
    title: str = Field(max_length=120)
    kind: ScenarioKind
    counterpart: str = Field(max_length=80)
    context: str = Field(default="", max_length=2000)
    difficulty: Difficulty = Field(default=Difficulty.MEDIUM)
    created_at: datetime = Field(default_factory=utc_now)


class ScenarioItem(SQLModel, table=True):
    __tablename__ = "scenario_items"
    __table_args__ = (
        CheckConstraint(
            f"position BETWEEN 1 AND {MAX_ITEMS}", name="ck_item_position_range"
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    scenario_id: int = Field(foreign_key="scenarios.id", index=True)
    position: int = Field(ge=1, le=MAX_ITEMS)
    name: str = Field(max_length=60)
    unit: Unit
    direction: Direction
    start_value: float
    target_value: float
    hidden_limit: float


class Attempt(SQLModel, table=True):
    __tablename__ = "attempts"

    id: int | None = Field(default=None, primary_key=True)
    scenario_id: int = Field(foreign_key="scenarios.id", index=True)
    status: AttemptStatus = Field(default=AttemptStatus.ACTIVE)
    parent_attempt_id: int | None = Field(default=None, foreign_key="attempts.id")
    forked_at_round: int | None = None
    created_at: datetime = Field(default_factory=utc_now)
    closed_at: datetime | None = None


class Round(SQLModel, table=True):
    __tablename__ = "rounds"
    __table_args__ = (
        UniqueConstraint("attempt_id", "number", name="uq_round_attempt_number"),
        CheckConstraint(
            f"number BETWEEN 1 AND {MAX_ROUNDS}", name="ck_round_number_range"
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    attempt_id: int = Field(foreign_key="attempts.id", index=True)
    number: int = Field(ge=1, le=MAX_ROUNDS)
    user_message: str = Field(max_length=2000)
    counterpart_message: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class AgreedValue(SQLModel, table=True):
    __tablename__ = "agreed_values"

    id: int | None = Field(default=None, primary_key=True)
    attempt_id: int = Field(foreign_key="attempts.id")
    item_id: int = Field(foreign_key="scenario_items.id")
    value: float


# --- Request schemas ---

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Counterpart = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
Context = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ItemName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Amount = Annotated[float, PydanticField(ge=0, allow_inf_nan=False)]


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class PartialUpdate(StrictModel):
    """PATCH body: omitted fields stay unchanged, explicit nulls are rejected."""

    @model_validator(mode="before")
    @classmethod
    def reject_nulls(cls, data: Any) -> Any:
        if isinstance(data, dict):
            nulls = sorted(k for k, v in data.items() if v is None)
            if nulls:
                raise ValueError(f"fields cannot be null: {', '.join(nulls)}")
        return data


class ItemCreate(StrictModel):
    name: ItemName
    unit: Unit
    direction: Direction
    start_value: Amount
    target_value: Amount

    @model_validator(mode="after")
    def target_better_than_start(self) -> Self:
        if (
            self.direction is Direction.MORE
            and not self.target_value > self.start_value
        ):
            raise ValueError(
                "target_value must be greater than start_value when direction is MORE"
            )
        if (
            self.direction is Direction.LESS
            and not self.target_value < self.start_value
        ):
            raise ValueError(
                "target_value must be less than start_value when direction is LESS"
            )
        if self.unit == Unit.PERCENT and max(self.start_value, self.target_value) > 100:
            raise ValueError(
                "start_value and target_value must be at most 100 when unit is PERCENT"
            )
        return self


def _unique_item_names(items: list[ItemCreate]) -> list[ItemCreate]:
    seen: set[str] = set()
    for item in items:
        key = item.name.casefold()
        if key in seen:
            raise ValueError(f"item names must be unique; '{item.name}' repeats")
        seen.add(key)
    return items


ItemList = Annotated[
    list[ItemCreate],
    PydanticField(min_length=1, max_length=MAX_ITEMS),
    AfterValidator(_unique_item_names),
]


class ScenarioCreate(StrictModel):
    title: Title
    kind: ScenarioKind
    counterpart: Counterpart
    context: Context = ""
    difficulty: Difficulty = Difficulty.MEDIUM
    items: ItemList


class ScenarioUpdate(PartialUpdate):
    """Every field optional. `items`, if sent, replaces the full list."""

    title: Title | None = None
    kind: ScenarioKind | None = None
    counterpart: Counterpart | None = None
    context: Context | None = None
    difficulty: Difficulty | None = None
    items: ItemList | None = None


UserMessage = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class RoundCreate(StrictModel):
    user_message: UserMessage


class ForkCreate(StrictModel):
    """Upper bound against the parent's round count is checked by the route."""

    from_round: Annotated[int, PydanticField(ge=1, le=MAX_ROUNDS)]
    user_message: UserMessage


class AgreedItem(StrictModel):
    item_id: PositiveInt
    value: Amount


class CloseCreate(StrictModel):
    """DEAL: one value per scenario item (the route checks the set). NO_DEAL: none."""

    outcome: Literal[AttemptStatus.DEAL, AttemptStatus.NO_DEAL]
    agreed: list[AgreedItem] = []

    @model_validator(mode="after")
    def agreed_matches_outcome(self) -> Self:
        if self.outcome == AttemptStatus.NO_DEAL and self.agreed:
            raise ValueError("agreed must be empty when outcome is NO_DEAL")
        if self.outcome == AttemptStatus.DEAL and not self.agreed:
            raise ValueError("agreed needs a value for every item when outcome is DEAL")
        ids = [a.item_id for a in self.agreed]
        if len(ids) != len(set(ids)):
            raise ValueError("agreed lists the same item_id more than once")
        return self


# --- Response schemas. hidden_limit appears only in OutcomePublic. ---


def _as_utc(value: datetime) -> datetime:
    """SQLite drops the timezone; every stored time is UTC, so put it back."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class PublicModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ItemPublic(PublicModel):
    id: int
    position: int
    name: str
    unit: Unit
    direction: Direction
    start_value: float
    target_value: float


class ScenarioPublic(PublicModel):
    id: int
    title: str
    kind: ScenarioKind
    counterpart: str
    context: str
    difficulty: Difficulty
    created_at: UtcDatetime
    items: list[ItemPublic]


class RoundPublic(PublicModel):
    id: int
    attempt_id: int
    number: int
    user_message: str
    counterpart_message: str | None
    created_at: UtcDatetime


class AttemptPublic(PublicModel):
    id: int
    scenario_id: int
    status: AttemptStatus
    parent_attempt_id: int | None
    forked_at_round: int | None
    created_at: UtcDatetime
    closed_at: UtcDatetime | None
    rounds: list[RoundPublic] = []

    @computed_field
    @property
    def rounds_used(self) -> int:
        return len(self.rounds)

    @computed_field
    @property
    def max_rounds(self) -> int:
        return MAX_ROUNDS


class OutcomePublic(PublicModel):
    """One item's result after an attempt closes. Only here is the limit shown.

    gap_to_limit: how much more the counterpart would have given. 0 for
    REACHED_TARGET and MAXED_OUT, null for NO_DEAL.
    """

    item_id: int
    name: str
    unit: Unit
    direction: Direction
    start_value: float
    target_value: float
    agreed: float | None
    hidden_limit: float
    verdict: ItemVerdict
    gap_to_limit: float | None
    target_was_reachable: bool
