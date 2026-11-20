import random
from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session, col, select

from app.db import DbSession
from app.limits import generate_limit
from app.models import (
    Attempt,
    Difficulty,
    ItemCreate,
    ItemPublic,
    Scenario,
    ScenarioCreate,
    ScenarioItem,
    ScenarioPublic,
    ScenarioUpdate,
)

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
    db: Session, payload: ScenarioCreate, rng: random.Random
) -> Scenario:
    scenario = Scenario.model_validate(payload.model_dump(exclude={"items"}))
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


# --- routes ---


@router.post("", response_model=ScenarioPublic, status_code=status.HTTP_201_CREATED)
def create_scenario(payload: ScenarioCreate, db: DbSession, rng: Rng) -> ScenarioPublic:
    return to_public(db, insert_scenario(db, payload, rng))


@router.get("", response_model=list[ScenarioPublic])
def list_scenarios(
    db: DbSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[ScenarioPublic]:
    scenarios = db.exec(
        select(Scenario).order_by(col(Scenario.id)).offset(offset).limit(limit)
    ).all()
    items_by_scenario: dict[int, list[ScenarioItem]] = {s.id: [] for s in scenarios}
    for item in _items_of(db, list(items_by_scenario)):
        items_by_scenario[item.scenario_id].append(item)
    return [_to_public(s, items_by_scenario[s.id]) for s in scenarios]


@router.get("/{scenario_id}", response_model=ScenarioPublic)
def read_scenario(scenario_id: int, db: DbSession) -> ScenarioPublic:
    return to_public(db, get_scenario_or_404(db, scenario_id))


@router.patch("/{scenario_id}", response_model=ScenarioPublic)
def update_scenario(
    scenario_id: int, payload: ScenarioUpdate, db: DbSession, rng: Rng
) -> ScenarioPublic:
    scenario = get_scenario_or_404(db, scenario_id)
    reject_if_attempted(db, scenario_id, "edited")

    changes = payload.model_dump(exclude_unset=True, exclude={"items"})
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


@router.delete("/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scenario(scenario_id: int, db: DbSession) -> None:
    scenario = get_scenario_or_404(db, scenario_id)
    reject_if_attempted(db, scenario_id, "deleted")
    for item in _items_of(db, [scenario_id]):
        db.delete(item)
    db.flush()  # items go first, so the foreign key is never violated
    db.delete(scenario)
    db.commit()
