"""Compute the same readiness facts for one negotiation or an overview page."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlmodel import Session, col, func, select

from app.limits import above_floor, is_better_or_equal
from app.models import (
    AgreedValue,
    Argument,
    Attempt,
    AttemptStatus,
    BestValue,
    PrepSteps,
    Round,
    ScenarioOverview,
    ScenarioPublic,
    SummaryPublic,
)


@dataclass
class _Progress:
    tries: int = 0
    closed_tries: int = 0
    latest_active: int | None = None
    argument_count: int = 0
    practised: bool = False
    # Keep terms grouped by deal. Several partial successes must never count
    # as one deal that met the user's floor on all terms.
    agreements: dict[int, dict[int, float]] = field(default_factory=dict)


def _summary(scenario: ScenarioPublic, progress: _Progress) -> SummaryPublic:
    best: list[BestValue] = []
    for item in scenario.items:
        value: float | None = None
        for values in progress.agreements.values():
            candidate = values.get(item.id)
            if candidate is None:
                continue
            if value is None or not is_better_or_equal(
                value, candidate, item.direction
            ):
                value = candidate
        best.append(
            BestValue(
                item_id=item.id,
                value=value,
                above_floor=None if value is None else above_floor(item, value),
            )
        )

    closed_above_floor = any(
        all(
            item.id in values and above_floor(item, values[item.id])
            for item in scenario.items
        )
        for values in progress.agreements.values()
    )
    steps = PrepSteps(
        date_set=scenario.meeting_at is not None,
        arguments=progress.argument_count >= 1,
        practised=progress.practised,
        closed_above_floor=closed_above_floor,
    )
    return SummaryPublic(
        tries=progress.tries,
        closed_tries=progress.closed_tries,
        argument_count=progress.argument_count,
        best=best,
        steps=steps,
        ready_steps=sum(steps.model_dump().values()),
    )


def with_summaries(
    db: Session, scenarios: Sequence[ScenarioPublic]
) -> list[ScenarioOverview]:
    """Four queries per page regardless of the scenario or attempt count.

    Filter on this page's scenario IDs throughout. No conversation text,
    preparation notes or complete attempt records are needed for the overview.
    """
    if not scenarios:
        return []
    ids = [s.id for s in scenarios]
    progress = {sid: _Progress() for sid in ids}
    counts = (
        select(Attempt.scenario_id, Attempt.status, func.count(), func.max(Attempt.id))
        .where(col(Attempt.scenario_id).in_(ids))
        .group_by(col(Attempt.scenario_id), col(Attempt.status))
    )
    for sid, status, count, latest in db.exec(counts):
        progress[sid].tries += count
        if status == AttemptStatus.ACTIVE:
            progress[sid].latest_active = latest
        else:
            progress[sid].closed_tries += count
    for sid, count in db.exec(
        select(Argument.scenario_id, func.count())
        .where(col(Argument.scenario_id).in_(ids))
        .group_by(col(Argument.scenario_id))
    ):
        progress[sid].argument_count = count
    for sid in db.exec(
        select(Attempt.scenario_id)
        .join(Round)
        .where(col(Attempt.scenario_id).in_(ids))
        .distinct()
    ):
        progress[sid].practised = True
    for sid, aid, item_id, value in db.exec(
        select(Attempt.scenario_id, Attempt.id, AgreedValue.item_id, AgreedValue.value)
        .join(AgreedValue)
        .where(col(Attempt.scenario_id).in_(ids), Attempt.status == AttemptStatus.DEAL)
    ):
        progress[sid].agreements.setdefault(aid, {})[item_id] = value
    return [
        ScenarioOverview(
            **scenario.model_dump(),
            summary=_summary(scenario, progress[scenario.id]),
            latest_active_attempt_id=progress[scenario.id].latest_active,
        )
        for scenario in scenarios
    ]
