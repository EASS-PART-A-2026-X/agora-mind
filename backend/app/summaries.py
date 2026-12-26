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
    latest_active_rounds: int = 0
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
    # One row per attempt, with its round count: the tries and closed_tries
    # counts and the latest active try all come from this single query.
    # The latest active try is the one with the most rounds played, not the
    # newest: a one-round fork must not shadow the try it branched from.
    # Ties go to the highest id.
    counts = (
        select(
            Attempt.scenario_id,
            Attempt.status,
            Attempt.id,
            func.count(Round.id),
        )
        .join(Round, col(Round.attempt_id) == Attempt.id, isouter=True)
        .where(col(Attempt.scenario_id).in_(ids))
        .group_by(col(Attempt.scenario_id), Attempt.status, Attempt.id)
    )
    for sid, status, aid, rounds in db.exec(counts):
        progress[sid].tries += 1
        if status == AttemptStatus.ACTIVE:
            current = progress[sid].latest_active
            if current is None or (rounds, aid) > (
                progress[sid].latest_active_rounds,
                current,
            ):
                progress[sid].latest_active = aid
                progress[sid].latest_active_rounds = rounds
        else:
            progress[sid].closed_tries += 1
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
