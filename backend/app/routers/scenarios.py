import random
import re
from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic_core import PydanticCustomError
from sqlalchemy import delete
from sqlmodel import Session, col, select

from app.analytics import TrackerDep
from app.db import DbSession
from app.limits import generate_limit
from app.models import (
    LOCKED_BY_ATTEMPTS,
    AgreedValue,
    Argument,
    Attempt,
    AttemptFeedback,
    Difficulty,
    ItemCreate,
    ItemPublic,
    Round,
    RoundOffer,
    Scenario,
    ScenarioCopy,
    ScenarioCreate,
    ScenarioItem,
    ScenarioKind,
    ScenarioOverview,
    ScenarioPublic,
    ScenarioUpdate,
    check_kind_label,
)
from app.summaries import with_summaries

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


def get_rng() -> random.Random:
    """Source of hidden limits. Tests override this with a seeded Random."""
    return random.Random()


Rng = Annotated[random.Random, Depends(get_rng)]


# --- helpers (also used by the seed) ---


def build_items(
    scenario_id: int,
    items: Sequence[ItemCreate],
    difficulty: Difficulty,
    rng: random.Random,
) -> list[ScenarioItem]:
    """Table rows for validated items, numbered 1.. in order, each with a limit."""
    return [
        ScenarioItem(
            scenario_id=scenario_id,
            position=position,
            **item.model_dump(),
            hidden_limit=generate_limit(
                item.start_value,
                item.target_value,
                item.direction,
                difficulty,
                item.unit,
                rng,
            ),
        )
        for position, item in enumerate(items, start=1)
    ]


def insert_scenario(
    db: Session, payload: ScenarioCreate, rng: random.Random, is_example: bool = False
) -> Scenario:
    scenario = Scenario.model_validate(
        payload.model_dump(exclude={"items"}) | {"is_example": is_example}
    )
    db.add(scenario)
    db.flush()  # assigns scenario.id inside the same transaction
    db.add_all(build_items(scenario.id, payload.items, payload.difficulty, rng))
    db.commit()
    db.refresh(scenario)
    return scenario


def _items_of(db: Session, scenario_ids: Sequence[int]) -> list[ScenarioItem]:
    return list(
        db.exec(
            select(ScenarioItem)
            .where(col(ScenarioItem.scenario_id).in_(scenario_ids))
            .order_by(col(ScenarioItem.scenario_id), col(ScenarioItem.position))
        ).all()
    )


def items_by_scenario(
    db: Session, scenario_ids: Sequence[int]
) -> dict[int, list[ScenarioItem]]:
    groups: dict[int, list[ScenarioItem]] = {sid: [] for sid in scenario_ids}
    for item in _items_of(db, scenario_ids):
        groups[item.scenario_id].append(item)
    return groups


def _to_public(scenario: Scenario, items: Sequence[ScenarioItem]) -> ScenarioPublic:
    # Items go through ItemPublic, which has no hidden_limit field.
    return ScenarioPublic.model_validate(
        {
            **scenario.model_dump(),
            "items": [ItemPublic.model_validate(item) for item in items],
        }
    )


def to_public(db: Session, scenario: Scenario) -> ScenarioPublic:
    return _to_public(scenario, _items_of(db, [scenario.id]))


def get_scenario_or_404(db: Session, scenario_id: int) -> Scenario:
    scenario = db.get(Scenario, scenario_id)
    if scenario is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Scenario {scenario_id} not found"
        )
    return scenario


def reject_if_attempted(db: Session, scenario_id: int, action: str) -> None:
    has_attempt = db.exec(
        select(Attempt.id).where(Attempt.scenario_id == scenario_id)
    ).first()
    if has_attempt is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Scenario {scenario_id} has attempts and can no longer be {action}",
        )


def _kind_label_after_update(scenario: Scenario, payload: ScenarioUpdate) -> str:
    """The kind_label the scenario will have, checked against its new kind.

    Changing the kind away from OTHER without sending a label clears it.
    A mismatch is a 422 at ["body", "kind_label"], like ScenarioCreate's.
    """
    kind = payload.kind or ScenarioKind(scenario.kind)
    if "kind_label" in payload.model_fields_set:
        label = payload.kind_label or ""
    elif payload.kind is not None and kind is not ScenarioKind.OTHER:
        label = ""
    else:
        label = scenario.kind_label
    try:
        return check_kind_label(kind, label)
    except PydanticCustomError as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            [
                {
                    "loc": ["body", "kind_label"],
                    "msg": error.message(),
                    "type": error.type,
                }
            ],
        ) from None


# --- routes ---


@router.post("", response_model=ScenarioPublic, status_code=status.HTTP_201_CREATED)
def create_scenario(
    payload: ScenarioCreate, db: DbSession, rng: Rng, track: TrackerDep
) -> ScenarioPublic:
    scenario = insert_scenario(db, payload, rng)  # committed
    track(
        "scenario_created",
        kind=str(scenario.kind),
        item_count=len(payload.items),
        difficulty=str(scenario.difficulty),
    )
    return to_public(db, scenario)


@router.get("", response_model=list[ScenarioOverview | ScenarioPublic])
def list_scenarios(
    db: DbSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    include_summary: bool = False,
) -> list[ScenarioPublic] | list[ScenarioOverview]:
    """Optionally include readiness and the latest active try in each row."""
    scenarios = db.exec(
        select(Scenario)
        .order_by(col(Scenario.id).desc())  # newest first
        .offset(offset)
        .limit(limit)
    ).all()
    groups = items_by_scenario(db, [s.id for s in scenarios])
    public = [_to_public(s, groups[s.id]) for s in scenarios]
    return with_summaries(db, public) if include_summary else public


@router.get("/{scenario_id}", response_model=ScenarioPublic)
def read_scenario(scenario_id: int, db: DbSession) -> ScenarioPublic:
    return to_public(db, get_scenario_or_404(db, scenario_id))


@router.patch("/{scenario_id}", response_model=ScenarioPublic)
def update_scenario(
    scenario_id: int, payload: ScenarioUpdate, db: DbSession, rng: Rng
) -> ScenarioPublic:
    scenario = get_scenario_or_404(db, scenario_id)
    # The body is checked first: a label that doesn't fit the kind is a 422 even
    # when the scenario has attempts.
    kind_label = _kind_label_after_update(scenario, payload)
    # Title, context, meeting time and who the counterpart is may change at any
    # time; kind, difficulty and items would change what past attempts meant.
    if payload.model_fields_set & LOCKED_BY_ATTEMPTS:
        reject_if_attempted(db, scenario_id, "edited")

    changes = payload.model_dump(exclude_unset=True, exclude={"items"})
    changes["kind_label"] = kind_label
    scenario.sqlmodel_update(changes)
    db.add(scenario)

    # Limits depend on the items and the difficulty, so either change redraws them.
    if payload.items is not None or "difficulty" in changes:
        old_items = _items_of(db, [scenario_id])
        new_items = (
            payload.items
            if payload.items is not None
            else [
                ItemCreate.model_validate(
                    item.model_dump(include=set(ItemCreate.model_fields))
                )
                for item in old_items
            ]
        )
        for item in old_items:
            db.delete(item)
        db.add_all(build_items(scenario_id, new_items, scenario.difficulty, rng))

    db.commit()
    db.refresh(scenario)
    return to_public(db, scenario)


LEVEL_WORDS = {
    Difficulty.EASY: "Easy",
    Difficulty.MEDIUM: "Medium",
    Difficulty.HARD: "Hard",
}
LEVEL_SUFFIX = re.compile(r" \((Easy|Medium|Hard)\)$")
MAX_TITLE = 120


def copy_title(title: str, difficulty: Difficulty) -> str:
    """ "Raise talk" or "Raise talk (Easy)" -> "Raise talk (Hard)", cut to fit."""
    suffix = f" ({LEVEL_WORDS[difficulty]})"
    base = LEVEL_SUFFIX.sub("", title)
    return base[: MAX_TITLE - len(suffix)].rstrip() + suffix


@router.post(
    "/{scenario_id}/copy",
    response_model=ScenarioPublic,
    status_code=status.HTTP_201_CREATED,
)
def copy_scenario(
    scenario_id: int,
    payload: ScenarioCopy,
    db: DbSession,
    rng: Rng,
    track: TrackerDep,
) -> ScenarioPublic:
    """The same negotiation at another level: fields, items and arguments are
    copied, the hidden limits are drawn again for the new level, and it has no
    tries. The source is never changed."""
    source = get_scenario_or_404(db, scenario_id)
    fields = source.model_dump(exclude={"id", "created_at", "is_example"})
    copy = Scenario.model_validate(
        fields
        | {
            "title": copy_title(source.title, payload.difficulty),
            "difficulty": payload.difficulty,
            "counterpart_traits": list(source.counterpart_traits),
            "is_example": False,
        }
    )
    db.add(copy)
    db.flush()  # assigns copy.id inside the same transaction
    items = [
        ItemCreate.model_validate(item.model_dump(include=set(ItemCreate.model_fields)))
        for item in _items_of(db, [scenario_id])
    ]
    db.add_all(build_items(copy.id, items, payload.difficulty, rng))
    arguments = db.exec(
        select(Argument)
        .where(Argument.scenario_id == scenario_id)
        .order_by(col(Argument.position), col(Argument.id))
    ).all()
    db.add_all(
        Argument(
            scenario_id=copy.id,
            text=argument.text,
            priority=argument.priority,
            position=argument.position,
        )
        for argument in arguments
    )
    db.commit()
    db.refresh(copy)
    track("scenario_copied")
    return to_public(db, copy)


@router.delete("/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scenario(
    scenario_id: int, db: DbSession, include_attempts: bool = False
) -> None:
    scenario = get_scenario_or_404(db, scenario_id)
    if include_attempts:
        attempt_ids = select(Attempt.id).where(Attempt.scenario_id == scenario_id)
        round_ids = select(Round.id).where(col(Round.attempt_id).in_(attempt_ids))
        db.exec(delete(RoundOffer).where(col(RoundOffer.round_id).in_(round_ids)))
        db.exec(delete(AgreedValue).where(col(AgreedValue.attempt_id).in_(attempt_ids)))
        db.exec(delete(Round).where(col(Round.attempt_id).in_(attempt_ids)))
        # Feedback points at the attempt with an enforced foreign key, so it
        # goes before the attempts (as in delete_attempt).
        db.exec(
            delete(AttemptFeedback).where(
                col(AttemptFeedback.attempt_id).in_(attempt_ids)
            )
        )
        # One statement removes the whole tree, including its parent references.
        db.exec(delete(Attempt).where(col(Attempt.scenario_id) == scenario_id))
    else:
        reject_if_attempted(db, scenario_id, "deleted")
    for item in _items_of(db, [scenario_id]):
        db.delete(item)
    for argument in db.exec(
        select(Argument).where(Argument.scenario_id == scenario_id)
    ).all():
        db.delete(argument)
    db.flush()  # items and arguments go first, so foreign keys are never violated
    db.delete(scenario)
    db.commit()
