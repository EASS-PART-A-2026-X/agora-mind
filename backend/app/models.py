import json
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    StringConstraints,
    ValidationInfo,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic import Field as PydanticField
from pydantic_core import PydanticCustomError
from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    LargeBinary,
    UniqueConstraint,
)
from sqlalchemy import text as sql_text
from sqlmodel import Field, SQLModel

MAX_ITEMS = 6
MAX_ROUNDS = 10  # the absolute cap on rounds in a try, whatever the difficulty
MAX_ARGUMENTS = 10
# Rounds per try, by difficulty: Easy 3, Medium 5, Hard 10. MAX_ROUNDS stays
# only as the absolute cap (the database check, the request schemas).
# Filled in after Difficulty below (it is defined further down this file).
ROUNDS_BY_DIFFICULTY: dict["Difficulty", int] = {}


def max_rounds_for(difficulty: "Difficulty | str") -> int:
    """How many rounds a try of this difficulty lasts."""
    return ROUNDS_BY_DIFFICULTY[Difficulty(difficulty)]


MAX_TRAITS = 5
MAX_KIND_LABEL = 30
MAX_UNIT_LABEL = 20
MAX_DISPLAY_NAME = 40
MAX_AVATAR_BYTES = 300 * 1024
MAX_PROFILE_IMAGES = 12
MAX_DRAFT_BYTES = 20 * 1024
PROFILE_ID = 1  # a single user until ownership comes
DRAFT_ID = 1  # one set-up draft until ownership comes
# The preset avatars the frontend can draw; an uploaded picture is "image:<id>".
AVATAR_PRESETS = tuple(f"preset-{n}" for n in range(1, 9))
IMAGE_AVATAR = "image:"


def utc_now() -> datetime:
    return datetime.now(UTC)


# --- Enums ---


class ScenarioKind(StrEnum):
    JOB_TERMS = "JOB_TERMS"
    PURCHASE = "PURCHASE"
    FREELANCE = "FREELANCE"
    OTHER = "OTHER"  # described by the scenario's kind_label


class Difficulty(StrEnum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


ROUNDS_BY_DIFFICULTY.update(
    {Difficulty.EASY: 3, Difficulty.MEDIUM: 5, Difficulty.HARD: 10}
)


class Unit(StrEnum):
    CURRENCY = "CURRENCY"
    DAYS = "DAYS"
    HOURS = "HOURS"
    PERCENT = "PERCENT"
    COUNT = "COUNT"
    CUSTOM = "CUSTOM"  # described by the item's unit_label


class Direction(StrEnum):
    """MORE: the user wants a higher value (salary). LESS: a lower one (price)."""

    MORE = "MORE"
    LESS = "LESS"


class AttemptStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DEAL = "DEAL"
    NO_DEAL = "NO_DEAL"


class ArgumentPriority(StrEnum):
    """LEAD: open with it. BACKUP: keep it in reserve."""

    LEAD = "LEAD"
    BACKUP = "BACKUP"


class ReplySource(StrEnum):
    """Who wrote a round's counterpart_message.

    Member names equal their values on purpose: SQLModel stores an enum's name,
    and older databases get the column filled with the text 'scripted'.
    """

    ai = "ai"  # the AI service's /reply; every new round
    scripted = "scripted"  # older rounds only (see below)


class Strength(StrEnum):
    """How strong the AI service rated the user's argument in a round.

    Member names equal their values, like ReplySource: SQLModel stores the name.
    """

    STRONG = "STRONG"
    FAIR = "FAIR"
    WEAK = "WEAK"


class Assessment(StrEnum):
    """What happened when the backend tried to rate a round's argument.

    none: round 1 (never assessed). skipped: every offer was already at its
    limit, so /assess was not called. unavailable: no rating was made because
    the previous round has no saved offers (a database from before offers
    existed); such a round climbs, as the old schedule did. invalid: only
    rows saved before the redo round (25 Dec 2026) carry it — since then an
    unratable message rates WEAK instead, so no new round is ever "invalid".
    assessed: a valid rating came back. A failed /assess call is never stored:
    the round is a 503 and nothing is written. Before the online-only change
    (25 Dec 2026) "unavailable" also meant AI_SERVICE_URL was empty and the
    round was answered from scripted words; new rounds never get it for that
    reason any more.
    Member names equal their values, like ReplySource: SQLModel stores the name.
    """

    none = "none"
    skipped = "skipped"
    unavailable = "unavailable"
    invalid = "invalid"
    assessed = "assessed"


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
    kind_label: str = Field(default="", max_length=MAX_KIND_LABEL)
    counterpart: str = Field(max_length=80)
    context: str = Field(default="", max_length=1000)
    difficulty: Difficulty = Field(default=Difficulty.MEDIUM)
    created_at: datetime = Field(default_factory=utc_now)
    meeting_at: datetime | None = None  # UTC
    counterpart_role: str = Field(default="", max_length=80)
    counterpart_traits: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    # True only for the examples the backend adds to an empty database. Never
    # set by a client: ScenarioCreate and ScenarioUpdate have no such field.
    is_example: bool = Field(default=False)


class SavedLabel(SQLModel, table=True):
    """A kind or unit name the user confirmed in the set-up, kept for next
    time even if that negotiation was never created. Unique per kind,
    ignoring case (checked by the route)."""

    __tablename__ = "saved_labels"

    id: int | None = Field(default=None, primary_key=True)
    kind: str = Field(max_length=4, index=True)  # "kind" or "unit"
    text: str = Field(max_length=MAX_KIND_LABEL)
    created_at: datetime = Field(default_factory=utc_now)


class AppMeta(SQLModel, table=True):
    """Facts about the database itself, as key and value. "examples_added"
    records that the first start has happened, so examples go in only once."""

    __tablename__ = "app_meta"

    key: str = Field(primary_key=True, max_length=40)
    value: str = Field(default="", max_length=200)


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
    unit_label: str = Field(default="", max_length=MAX_UNIT_LABEL)
    direction: Direction
    start_value: float
    target_value: float
    walk_away_value: float  # the user's floor; it never affects hidden_limit
    hidden_limit: float


class Argument(SQLModel, table=True):
    """A point the user plans to make. Arguments may change at any time."""

    __tablename__ = "arguments"

    id: int | None = Field(default=None, primary_key=True)
    scenario_id: int = Field(foreign_key="scenarios.id", index=True)
    text: str = Field(max_length=300)
    priority: ArgumentPriority = Field(default=ArgumentPriority.BACKUP)
    position: int
    created_at: datetime = Field(default_factory=utc_now)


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
    user_message: str = Field(max_length=500)
    counterpart_message: str | None = None
    # The SQL default lets older code (a rollback) insert rounds without it.
    reply_source: ReplySource = Field(
        default=ReplySource.scripted,
        sa_column_kwargs={"server_default": ReplySource.scripted.value},
    )
    # The SQL default is what an older round gets (its offer followed the old
    # schedule, so it climbed); the upgrade sets round 1 to "none".
    assessment: Assessment = Field(
        default=Assessment.unavailable,
        sa_column_kwargs={"server_default": Assessment.unavailable.value},
    )
    # The rating: None unless assessment is "assessed".
    argument_strength: Strength | None = None
    # True when the rating and the roll moved the counterpart this round.
    argument_moved: bool = Field(
        default=False, sa_column_kwargs={"server_default": sql_text("0")}
    )
    # NULL means this row predates variable concessions and used at most one step.
    concession_steps: int | None = Field(default=None, ge=0, le=1)
    created_at: datetime = Field(default_factory=utc_now)


class RoundOffer(SQLModel, table=True):
    """The counterpart's offer for one item in one round."""

    __tablename__ = "round_offers"
    __table_args__ = (
        UniqueConstraint("round_id", "item_id", name="uq_round_offer_item"),
    )

    id: int | None = Field(default=None, primary_key=True)
    round_id: int = Field(foreign_key="rounds.id", index=True)
    item_id: int = Field(foreign_key="scenario_items.id")
    value: float


class AgreedValue(SQLModel, table=True):
    __tablename__ = "agreed_values"

    id: int | None = Field(default=None, primary_key=True)
    attempt_id: int = Field(foreign_key="attempts.id")
    item_id: int = Field(foreign_key="scenario_items.id")
    value: float


class AttemptFeedback(SQLModel, table=True):
    """The coach's review of a closed attempt (one per attempt; a new one
    replaces it). `review` holds rounds, strengths, missed and next_try as the
    AI service returned them, after the backend validated them."""

    __tablename__ = "attempt_feedback"

    id: int | None = Field(default=None, primary_key=True)
    attempt_id: int = Field(foreign_key="attempts.id", unique=True)
    review: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    model: str
    created_at: datetime = Field(default_factory=utc_now)


class Profile(SQLModel, table=True):
    """The one user's profile (id PROFILE_ID), created on first read.

    `avatar` is a preset id or "image:<id>" (a ProfileImage). `avatar_image`
    is the single image of an older database; it is moved into
    profile_images on start and stays empty from then on.
    """

    __tablename__ = "profile"

    id: int | None = Field(default=None, primary_key=True)
    display_name: str = Field(default="You", max_length=MAX_DISPLAY_NAME)
    avatar: str = Field(default=AVATAR_PRESETS[0])
    avatar_image: bytes | None = Field(default=None, sa_column=Column(LargeBinary))
    updated_at: datetime = Field(default_factory=utc_now)


class ProfileImage(SQLModel, table=True):
    """A picture the user uploaded (PNG or JPEG, at most 300 KB, as sent)."""

    __tablename__ = "profile_images"

    id: int | None = Field(default=None, primary_key=True)
    data: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    created_at: datetime = Field(default_factory=utc_now)


class SetupDraft(SQLModel, table=True):
    """The set-up chat's state, kept for the frontend (one row, DRAFT_ID).
    The backend stores it as sent and never reads it."""

    __tablename__ = "setup_drafts"

    id: int | None = Field(default=None, primary_key=True)
    state: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    updated_at: datetime = Field(default_factory=utc_now)


# --- Wording shared by validators and the scripted counterpart ---


def format_value(value: float, unit: Unit, unit_label: str = "") -> str:
    """18000 -> "18,000", 12 DAYS -> "12 days", 7.5 PERCENT -> "7.5%",
    3 CUSTOM "sessions" -> "3 sessions"."""
    if float(value).is_integer():
        number = f"{int(value):,}"
    else:
        number = f"{value:,.2f}".rstrip("0").rstrip(".")
    match Unit(unit):
        case Unit.DAYS:
            return f"{number} day" if value == 1 else f"{number} days"
        case Unit.HOURS:
            return f"{number} hour" if value == 1 else f"{number} hours"
        case Unit.PERCENT:
            return f"{number}%"
        case Unit.CUSTOM if unit_label:
            return f"{number} {unit_label}"
        case _:
            return number


# --- Request schemas ---

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Counterpart = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
Context = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
ItemName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Amount = Annotated[float, PydanticField(ge=0, allow_inf_nan=False)]
Role = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
Trait = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)
]
KindLabel = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=MAX_KIND_LABEL)
]
UnitLabel = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=MAX_UNIT_LABEL)
]
DisplayName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_DISPLAY_NAME),
]
ArgumentText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]


def _unique_traits(traits: list[str]) -> list[str]:
    seen: set[str] = set()
    for trait in traits:
        key = trait.casefold()
        if key in seen:
            raise ValueError(f"traits must be unique; '{trait}' repeats")
        seen.add(key)
    return traits


Traits = Annotated[
    list[Trait],
    PydanticField(max_length=MAX_TRAITS),
    AfterValidator(_unique_traits),
]


def _to_utc(value: datetime) -> datetime:
    """A time without a zone is taken as UTC; any other zone is converted."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


MeetingAt = Annotated[datetime, AfterValidator(_to_utc)]


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class PartialUpdate(StrictModel):
    """PATCH body: omitted fields stay unchanged, explicit nulls are rejected,
    except for the fields in NULLABLE, where null clears the value."""

    NULLABLE: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="before")
    @classmethod
    def reject_nulls(cls, data: Any) -> Any:
        if isinstance(data, dict):
            nulls = sorted(
                k for k, v in data.items() if v is None and k not in cls.NULLABLE
            )
            if nulls:
                raise ValueError(f"fields cannot be null: {', '.join(nulls)}")
        return data


def check_kind_label(kind: ScenarioKind, label: str) -> str:
    """OTHER needs a label (1 to 30 characters); every other kind takes none."""
    if kind is ScenarioKind.OTHER and not label:
        raise PydanticCustomError(
            "kind_label_missing",
            "Give this kind of negotiation a short name, since you chose Other.",
        )
    if kind is not ScenarioKind.OTHER and label:
        raise PydanticCustomError(
            "kind_label_not_allowed",
            "Only the Other kind takes a name of its own; leave it empty.",
        )
    return label


class ItemCreate(StrictModel):
    """One thing to agree on. The messages of the checks below are sentences a
    person can act on; their `type` names the check for clients:
    unit_label_missing, unit_label_not_allowed, target_not_better,
    percent_over_100, floor_out_of_range."""

    name: ItemName
    unit: Unit
    unit_label: UnitLabel = PydanticField(default="", validate_default=True)
    direction: Direction
    start_value: Amount
    target_value: Amount
    walk_away_value: Amount

    @field_validator("unit_label")
    @classmethod
    def label_matches_unit(cls, label: str, info: ValidationInfo) -> str:
        unit = info.data.get("unit")
        if unit is None:  # the unit itself was invalid; that error is enough
            return label
        if unit is Unit.CUSTOM and not label:
            raise PydanticCustomError(
                "unit_label_missing",
                'Say how this is counted, for example "sessions", '
                "since you chose a custom unit.",
            )
        if unit is not Unit.CUSTOM and label:
            raise PydanticCustomError(
                "unit_label_not_allowed",
                "Only a custom unit takes a name of its own; leave it empty.",
            )
        return label

    def _fmt(self, value: float) -> str:
        return format_value(value, self.unit, self.unit_label)

    @model_validator(mode="after")
    def target_better_than_start(self) -> Self:
        now = self._fmt(self.start_value)
        if (
            self.direction is Direction.MORE
            and not self.target_value > self.start_value
        ):
            raise PydanticCustomError(
                "target_not_better",
                "Your target should be above what you have now ({now}), "
                "since you want more.",
                {"now": now},
            )
        if (
            self.direction is Direction.LESS
            and not self.target_value < self.start_value
        ):
            raise PydanticCustomError(
                "target_not_better",
                "Your target should be below what you have now ({now}), "
                "since you want less.",
                {"now": now},
            )
        if self.unit == Unit.PERCENT and max(self.start_value, self.target_value) > 100:
            raise PydanticCustomError(
                "percent_over_100",
                "A percentage can't be more than 100%, so keep what you have now "
                "and your target at 100 or below.",
            )
        low, high = sorted((self.start_value, self.target_value))
        if not low <= self.walk_away_value <= high:
            raise PydanticCustomError(
                "floor_out_of_range",
                "Your floor should be between what you have now ({now}) "
                "and your target ({target}).",
                {"now": now, "target": self._fmt(self.target_value)},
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
    kind_label: KindLabel = PydanticField(default="", validate_default=True)
    counterpart: Counterpart
    context: Context = ""
    difficulty: Difficulty = Difficulty.MEDIUM
    items: ItemList
    meeting_at: MeetingAt | None = None
    counterpart_role: Role = ""
    counterpart_traits: Traits = []

    @field_validator("kind_label")
    @classmethod
    def label_matches_kind(cls, label: str, info: ValidationInfo) -> str:
        kind = info.data.get("kind")
        return label if kind is None else check_kind_label(kind, label)


# Once a scenario has attempts these answer 409: past attempts must keep meaning
# the same thing. Every other field may change at any time.
LOCKED_BY_ATTEMPTS = frozenset({"kind", "difficulty", "items"})


class ScenarioUpdate(PartialUpdate):
    """Every field optional. `items`, if sent, replaces the full list.
    `meeting_at: null` clears the meeting time. `kind_label` is checked by the
    route against the kind the scenario will have after the update."""

    NULLABLE: ClassVar[frozenset[str]] = frozenset({"meeting_at"})

    title: Title | None = None
    kind: ScenarioKind | None = None
    kind_label: KindLabel | None = None
    counterpart: Counterpart | None = None
    context: Context | None = None
    difficulty: Difficulty | None = None
    items: ItemList | None = None
    meeting_at: MeetingAt | None = None
    counterpart_role: Role | None = None
    counterpart_traits: Traits | None = None


def _avatar_id(value: str) -> str:
    """A preset id, or "image:<id>" with a positive whole id."""
    if value in AVATAR_PRESETS:
        return value
    number = value.removeprefix(IMAGE_AVATAR)
    if value.startswith(IMAGE_AVATAR) and number.isascii() and number.isdigit():
        if int(number) > 0 and not number.startswith("0"):
            return value
    raise PydanticCustomError(
        "avatar_unknown",
        'Pick one of the pictures: "preset-1" to "preset-8", or "image:<id>".',
    )


AvatarId = Annotated[str, AfterValidator(_avatar_id)]


def image_avatar(image_id: int) -> str:
    return f"{IMAGE_AVATAR}{image_id}"


class ProfileUpdate(PartialUpdate):
    """`avatar` is a preset id or "image:<id>" (an uploaded picture)."""

    display_name: DisplayName | None = None
    avatar: AvatarId | None = None


def draft_size(state: dict[str, Any]) -> int:
    """Bytes of the state as compact UTF-8 JSON, the size that is limited."""
    return len(json.dumps(state, separators=(",", ":"), ensure_ascii=False).encode())


class DraftPut(BaseModel):
    """PUT /draft: exactly `state`, a JSON object of at most 20 KB. Text in it
    is kept exactly as sent (no stripping)."""

    model_config = ConfigDict(extra="forbid")

    state: dict[str, Any]

    @field_validator("state")
    @classmethod
    def fits(cls, state: dict[str, Any]) -> dict[str, Any]:
        if draft_size(state) > MAX_DRAFT_BYTES:
            raise PydanticCustomError(
                "draft_too_large", "The draft is larger than 20 KB."
            )
        return state


class ScenarioCopy(StrictModel):
    """POST /scenarios/{id}/copy: the level the copy is practised at."""

    difficulty: Difficulty


LabelText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_KIND_LABEL),
]


class LabelCreate(StrictModel):
    """POST /labels. A unit name is limited to what a unit_label can hold."""

    kind: Literal["kind", "unit"]
    text: LabelText

    @field_validator("text")
    @classmethod
    def unit_names_fit(cls, text: str, info: ValidationInfo) -> str:
        if info.data.get("kind") == "unit" and len(text) > MAX_UNIT_LABEL:
            raise PydanticCustomError(
                "unit_label_too_long",
                "A unit name can be at most {max} characters; shorten it.",
                {"max": MAX_UNIT_LABEL},
            )
        return text


class ArgumentCreate(StrictModel):
    text: ArgumentText
    priority: ArgumentPriority = ArgumentPriority.BACKUP


class ArgumentUpdate(PartialUpdate):
    text: ArgumentText | None = None
    priority: ArgumentPriority | None = None


REPHRASE_MESSAGE = (
    "Tell the other side what you want, give a reason, or ask a question "
    "about the offer. No round was used."
)


def check_message(text: str) -> str:
    # Note 10: any non-empty message gets a round — typos, emoji, a single
    # letter, punctuation, a bare number, a hostile line. The assessor rates
    # what carries no argument WEAK; nothing is blocked at the door for the
    # shape of the words. The one limit is length: a round message is at
    # most 500 characters (the frontend stops typing there and counts down
    # near the limit), so a longer one is a 422. (An unrelated task request
    # is still refused by the AI service itself, which answers 422
    # message_not_relevant for it.)
    return text


UserMessage = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    AfterValidator(check_message),
]


class RoundCreate(StrictModel):
    user_message: UserMessage


class ForkCreate(StrictModel):
    """Upper bound against the parent's round count is checked by the route."""

    from_round: Annotated[int, PydanticField(ge=1, le=MAX_ROUNDS)]
    user_message: UserMessage


class CloseCreate(StrictModel):
    """Only the outcome. A DEAL accepts the counterpart's latest offers, so the
    client never sends values (an `agreed` field is a 422)."""

    outcome: Literal[AttemptStatus.DEAL, AttemptStatus.NO_DEAL]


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
    unit_label: str
    direction: Direction
    start_value: float
    target_value: float
    walk_away_value: float


class ScenarioPublic(PublicModel):
    id: int
    title: str
    kind: ScenarioKind
    kind_label: str
    counterpart: str
    context: str
    difficulty: Difficulty
    created_at: UtcDatetime
    meeting_at: UtcDatetime | None
    counterpart_role: str
    counterpart_traits: list[str]
    is_example: bool
    items: list[ItemPublic]


class ArgumentPublic(PublicModel):
    id: int
    scenario_id: int
    text: str
    priority: ArgumentPriority
    position: int
    created_at: UtcDatetime


class OfferPublic(PublicModel):
    """above_floor: the value is at least as good as the item's walk_away_value."""

    item_id: int
    value: float
    above_floor: bool


class RoundPublic(PublicModel):
    """counterpart_offer: one entry per item, in item position order."""

    id: int
    attempt_id: int
    number: int
    user_message: str
    counterpart_message: str | None
    counterpart_offer: list[OfferPublic]
    reply_source: ReplySource
    assessment: Assessment
    argument_strength: Strength | None
    argument_moved: bool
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

    # Set by the router from the scenario's difficulty (Easy 3, Medium 5,
    # Hard 10); the default is the absolute cap, for rows read without one.
    max_rounds: int = MAX_ROUNDS


class HistoryResult(PublicModel):
    """The compact, closed-only result used by the history and room."""

    item_id: int
    name: str
    unit: Unit
    unit_label: str
    agreed: float | None
    above_floor: bool | None  # null for NO_DEAL
    verdict: ItemVerdict
    gap_to_limit: float | None


class ClosedAttemptPublic(AttemptPublic):
    results: list[HistoryResult]


class OutcomePublic(HistoryResult):
    """One item's result after an attempt closes. Only here is the limit shown.

    gap_to_limit: how much more the counterpart would have given. 0 for
    REACHED_TARGET and MAXED_OUT, null for NO_DEAL.
    """

    direction: Direction
    start_value: float
    target_value: float
    walk_away_value: float
    hidden_limit: float
    target_was_reachable: bool


class BestValue(BaseModel):
    """The best agreed value for one item across DEAL tries, or null if none."""

    item_id: int
    value: float | None
    above_floor: bool | None


class PrepSteps(BaseModel):
    date_set: bool  # the scenario has a meeting_at
    arguments: bool
    practised: bool
    closed_above_floor: bool


class SummaryPublic(BaseModel):
    """Computed by the backend so the frontend only displays it."""

    tries: int
    closed_tries: int
    argument_count: int
    best: list[BestValue]
    steps: PrepSteps
    ready_steps: int


class ScenarioOverview(ScenarioPublic):
    """Optional preparation and resume details on a page of scenarios."""

    summary: SummaryPublic
    latest_active_attempt_id: int | None


class SavedLabelPublic(PublicModel):
    id: int
    kind: Literal["kind", "unit"]
    text: str
    created_at: UtcDatetime


class LabelsPublic(BaseModel):
    """Saved labels plus labels in use, for suggestions. Distinct ignoring
    case, sorted ignoring case."""

    kind_labels: list[str]
    unit_labels: list[str]


class ItemCheckPublic(BaseModel):
    ok: bool


class ProfilePublic(PublicModel):
    display_name: str
    avatar: str
    updated_at: UtcDatetime


class ProfileImagePublic(PublicModel):
    id: int
    created_at: UtcDatetime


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
FeedbackLine = Annotated[str, PydanticField(min_length=1, max_length=200)]


class RoundNotePublic(BaseModel):
    number: int = PydanticField(ge=1, le=MAX_ROUNDS)
    tactic: Tactic
    note: FeedbackLine


class FeedbackReview(BaseModel):
    """The review part of the feedback: also the backend's copy of the AI
    service's /feedback response (without `model`), so it validates both."""

    rounds: list[RoundNotePublic] = PydanticField(min_length=1, max_length=MAX_ROUNDS)
    strengths: list[FeedbackLine] = PydanticField(min_length=1, max_length=3)
    missed: list[FeedbackLine] = PydanticField(default_factory=list, max_length=3)
    next_try: str = PydanticField(min_length=1, max_length=300)


class FeedbackPublic(FeedbackReview):
    attempt_id: int
    model: str
    created_at: UtcDatetime


class DraftPublic(PublicModel):
    state: dict[str, Any]
    updated_at: UtcDatetime
