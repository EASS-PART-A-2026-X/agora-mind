from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    PositiveInt,
    StringConstraints,
    model_validator,
)
from sqlmodel import Field, SQLModel


class SessionState(StrEnum):
    TURN_1 = "TURN_1"
    TURN_2 = "TURN_2"
    TURN_3 = "TURN_3"
    COMPLETED = "COMPLETED"


# --- Database tables (also used as response models) ---


class Dilemma(SQLModel, table=True):
    __tablename__ = "dilemmas"

    id: int | None = Field(default=None, primary_key=True)
    title: str = Field(max_length=120)
    prompt: str
    category: str = Field(max_length=50)


class SocraticSession(SQLModel, table=True):
    __tablename__ = "sessions"

    id: int | None = Field(default=None, primary_key=True)
    dilemma_id: int = Field(foreign_key="dilemmas.id", index=True)
    thesis: str
    state: SessionState = Field(default=SessionState.TURN_1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


# --- Request schemas ---

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Category = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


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


class DilemmaCreate(StrictModel):
    title: Title
    prompt: NonEmptyStr
    category: Category


class DilemmaUpdate(PartialUpdate):
    title: Title | None = None
    prompt: NonEmptyStr | None = None
    category: Category | None = None


class SessionCreate(StrictModel):
    dilemma_id: PositiveInt
    thesis: NonEmptyStr


class SessionUpdate(PartialUpdate):
    thesis: NonEmptyStr | None = None
    state: SessionState | None = None
