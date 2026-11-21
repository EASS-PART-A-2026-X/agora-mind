"""Arguments: the points the user plans to make in a negotiation.

Preparation, not history: arguments may be added, changed and deleted even when
the scenario has attempts. Rounds keep the text that was actually sent.
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import case
from sqlmodel import Session, col, func, select

from app.db import DbSession
from app.models import (
    MAX_ARGUMENTS,
    Argument,
    ArgumentCreate,
    ArgumentPriority,
    ArgumentPublic,
    ArgumentUpdate,
)
from app.routers.scenarios import get_scenario_or_404

router = APIRouter(tags=["arguments"])

TOO_MANY = f"A negotiation can have at most {MAX_ARGUMENTS} arguments"


def get_argument_or_404(db: Session, argument_id: int) -> Argument:
    argument = db.get(Argument, argument_id)
    if argument is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Argument {argument_id} not found"
        )
    return argument


def arguments_of(db: Session, scenario_id: int) -> list[Argument]:
    """LEAD first, then BACKUP; within each, by position."""
    lead_first = case((col(Argument.priority) == ArgumentPriority.LEAD, 0), else_=1)
    return list(
        db.exec(
            select(Argument)
            .where(Argument.scenario_id == scenario_id)
            .order_by(lead_first, col(Argument.position), col(Argument.id))
        ).all()
    )


def add_argument(db: Session, scenario_id: int, payload: ArgumentCreate) -> Argument:
    """Append at the next position. The caller commits. Also used by the seed."""
    count = db.exec(
        select(func.count())
        .select_from(Argument)
        .where(Argument.scenario_id == scenario_id)
    ).one()
    if count >= MAX_ARGUMENTS:
        raise HTTPException(status.HTTP_409_CONFLICT, TOO_MANY)
    last = db.exec(
        select(func.max(Argument.position)).where(Argument.scenario_id == scenario_id)
    ).one()
    argument = Argument(
        scenario_id=scenario_id,
        text=payload.text,
        priority=payload.priority,
        position=(last or 0) + 1,
    )
    db.add(argument)
    return argument


@router.post(
    "/scenarios/{scenario_id}/arguments",
    response_model=ArgumentPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_argument(
    scenario_id: int, payload: ArgumentCreate, db: DbSession
) -> ArgumentPublic:
    get_scenario_or_404(db, scenario_id)
    argument = add_argument(db, scenario_id, payload)
    db.commit()
    db.refresh(argument)
    return ArgumentPublic.model_validate(argument)


@router.get("/scenarios/{scenario_id}/arguments", response_model=list[ArgumentPublic])
def list_arguments(scenario_id: int, db: DbSession) -> list[ArgumentPublic]:
    get_scenario_or_404(db, scenario_id)
    return [ArgumentPublic.model_validate(a) for a in arguments_of(db, scenario_id)]


@router.patch("/arguments/{argument_id}", response_model=ArgumentPublic)
def update_argument(
    argument_id: int, payload: ArgumentUpdate, db: DbSession
) -> ArgumentPublic:
    argument = get_argument_or_404(db, argument_id)
    argument.sqlmodel_update(payload.model_dump(exclude_unset=True))
    db.add(argument)
    db.commit()
    db.refresh(argument)
    return ArgumentPublic.model_validate(argument)


@router.delete("/arguments/{argument_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_argument(argument_id: int, db: DbSession) -> None:
    db.delete(get_argument_or_404(db, argument_id))
    db.commit()
