"""GET /scenarios/{id}/summary: preparation progress and best results.

Every number here is computed by the backend, so the frontend only displays it:
it never compares tries, ranks them or decides that a step is done.
"""

from fastapi import APIRouter
from sqlmodel import col, func, select

from app.db import DbSession
from app.limits import is_better_or_equal
from app.models import (
    AgreedValue,
    Argument,
    Attempt,
    AttemptStatus,
    BestValue,
    Direction,
    PrepSteps,
    Round,
    SummaryPublic,
)
from app.routers.attempts import _items_of, above_floor
from app.routers.scenarios import get_scenario_or_404

router = APIRouter(tags=["summary"])


@router.get("/scenarios/{scenario_id}/summary", response_model=SummaryPublic)
def read_summary(scenario_id: int, db: DbSession) -> SummaryPublic:
    scenario = get_scenario_or_404(db, scenario_id)
    items = _items_of(db, scenario_id)
    attempts = db.exec(select(Attempt).where(Attempt.scenario_id == scenario_id)).all()
    attempt_ids = [a.id for a in attempts]
    deal_ids = {a.id for a in attempts if a.status == AttemptStatus.DEAL}

    argument_count = db.exec(
        select(func.count())
        .select_from(Argument)
        .where(Argument.scenario_id == scenario_id)
    ).one()
    practised = (
        db.exec(
            select(Round.id).where(col(Round.attempt_id).in_(attempt_ids)).limit(1)
        ).first()
        is not None
    )

    # Agreed values of every DEAL attempt, per attempt and per item.
    agreed: dict[int, dict[int, float]] = {aid: {} for aid in deal_ids}
    for row in db.exec(
        select(AgreedValue).where(col(AgreedValue.attempt_id).in_(deal_ids))
    ).all():
        agreed[row.attempt_id][row.item_id] = row.value

    best: list[BestValue] = []
    for item in items:
        direction = Direction(item.direction)
        value: float | None = None
        for values in agreed.values():
            candidate = values.get(item.id)
            if candidate is None:
                continue
            if value is None or not is_better_or_equal(value, candidate, direction):
                value = candidate
        best.append(
            BestValue(
                item_id=item.id,
                value=value,
                above_floor=None if value is None else above_floor(item, value),
            )
        )

    closed_above_floor = any(
        all(item.id in values and above_floor(item, values[item.id]) for item in items)
        for values in agreed.values()
    )
    steps = PrepSteps(
        date_set=scenario.meeting_at is not None,
        arguments=argument_count >= 1,
        practised=practised,
        closed_above_floor=closed_above_floor,
    )
    return SummaryPublic(
        tries=len(attempts),
        closed_tries=sum(a.status != AttemptStatus.ACTIVE for a in attempts),
        argument_count=argument_count,
        best=best,
        steps=steps,
        ready_steps=sum(steps.model_dump().values()),
    )
