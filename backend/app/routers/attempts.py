"""Attempts: one practice run of a scenario, made of numbered rounds.

History is immutable. Rounds are append-only: there is no PATCH or DELETE for a
single round. To "edit" a past answer, fork the attempt from that round; the
parent stays exactly as it was.

counterpart_message stays null in EX1. The counterpart (the AI service, EX3) will
propose it later; the backend still owns every rule.
"""

from collections.abc import Sequence
from typing import Annotated, NoReturn

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select

from app.db import DbSession
from app.limits import is_better_or_equal, item_verdict
from app.models import (
    MAX_ROUNDS,
    AgreedItem,
    AgreedValue,
    Attempt,
    AttemptPublic,
    AttemptStatus,
    CloseCreate,
    Direction,
    ForkCreate,
    ItemVerdict,
    OutcomePublic,
    Round,
    RoundCreate,
    RoundPublic,
    ScenarioItem,
    utc_now,
)
from app.routers.scenarios import get_scenario_or_404

router = APIRouter(tags=["attempts"])

# Deliberately generic: it must never hint at where the limit is.
TERMS_REFUSED = "The counterpart would not agree to these terms."


# --- helpers ---


def _body_error(field: str, msg: str) -> NoReturn:
    """A 422 with the same shape as FastAPI's own validation errors."""
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        [{"loc": ["body", field], "msg": msg, "type": "value_error"}],
    )


def get_attempt_or_404(db: Session, attempt_id: int) -> Attempt:
    attempt = db.get(Attempt, attempt_id)
    if attempt is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Attempt {attempt_id} not found"
        )
    return attempt


def _rounds_of(db: Session, attempt_ids: Sequence[int]) -> list[Round]:
    return list(
        db.exec(
            select(Round)
            .where(col(Round.attempt_id).in_(attempt_ids))
            .order_by(col(Round.attempt_id), col(Round.number))
        ).all()
    )


def _items_of(db: Session, scenario_id: int) -> list[ScenarioItem]:
    return list(
        db.exec(
            select(ScenarioItem)
            .where(ScenarioItem.scenario_id == scenario_id)
            .order_by(col(ScenarioItem.position))
        ).all()
    )


def _to_public(attempt: Attempt, rounds: Sequence[Round]) -> AttemptPublic:
    return AttemptPublic.model_validate(
        {
            **attempt.model_dump(),
            "rounds": [RoundPublic.model_validate(r) for r in rounds],
        }
    )


def to_public(db: Session, attempt: Attempt) -> AttemptPublic:
    return _to_public(attempt, _rounds_of(db, [attempt.id]))


def _round_count(db: Session, attempt_id: int) -> int:
    return db.exec(
        select(func.count()).select_from(Round).where(Round.attempt_id == attempt_id)
    ).one()


def _within_limit(item: ScenarioItem, value: float) -> bool:
    """Between start_value and hidden_limit, both inclusive."""
    direction = Direction(item.direction)
    return is_better_or_equal(value, item.start_value, direction) and (
        is_better_or_equal(item.hidden_limit, value, direction)
    )


# --- routes ---


@router.post(
    "/scenarios/{scenario_id}/attempts",
    response_model=AttemptPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_attempt(scenario_id: int, db: DbSession) -> AttemptPublic:
    get_scenario_or_404(db, scenario_id)
    attempt = Attempt(scenario_id=scenario_id)
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return _to_public(attempt, [])


@router.get("/attempts", response_model=list[AttemptPublic])
def list_attempts(
    db: DbSession,
    scenario_id: int | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AttemptPublic]:
    query = select(Attempt)
    if scenario_id is not None:
        query = query.where(Attempt.scenario_id == scenario_id)
    attempts = db.exec(
        query.order_by(col(Attempt.id)).offset(offset).limit(limit)
    ).all()
    rounds_by_attempt: dict[int, list[Round]] = {a.id: [] for a in attempts}
    for r in _rounds_of(db, list(rounds_by_attempt)):
        rounds_by_attempt[r.attempt_id].append(r)
    return [_to_public(a, rounds_by_attempt[a.id]) for a in attempts]


@router.get("/attempts/{attempt_id}", response_model=AttemptPublic)
def read_attempt(attempt_id: int, db: DbSession) -> AttemptPublic:
    return to_public(db, get_attempt_or_404(db, attempt_id))


@router.post(
    "/attempts/{attempt_id}/rounds",
    response_model=RoundPublic,
    status_code=status.HTTP_201_CREATED,
)
def add_round(attempt_id: int, payload: RoundCreate, db: DbSession) -> RoundPublic:
    """Append the next round. The server picks the number; the client cannot."""
    attempt = get_attempt_or_404(db, attempt_id)
    if attempt.status != AttemptStatus.ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} is {attempt.status} and takes no more rounds",
        )
    used = _round_count(db, attempt_id)
    if used >= MAX_ROUNDS:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} already has {MAX_ROUNDS} rounds; close it",
        )
    new_round = Round(
        attempt_id=attempt_id, number=used + 1, user_message=payload.user_message
    )
    db.add(new_round)
    try:
        db.commit()
    except IntegrityError:
        # Two requests raced for the same number; the unique constraint caught it.
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} changed meanwhile; reload it and try again",
        ) from None
    db.refresh(new_round)
    return RoundPublic.model_validate(new_round)


@router.post(
    "/attempts/{attempt_id}/fork",
    response_model=AttemptPublic,
    status_code=status.HTTP_201_CREATED,
)
def fork_attempt(attempt_id: int, payload: ForkCreate, db: DbSession) -> AttemptPublic:
    """A new ACTIVE attempt on the same scenario (so the same hidden limits).

    It copies rounds 1..from_round-1 with both messages, then adds round
    from_round with the new user_message. The parent is never modified.
    """
    parent = get_attempt_or_404(db, attempt_id)
    parent_rounds = _rounds_of(db, [attempt_id])
    if payload.from_round > len(parent_rounds):
        _body_error(
            "from_round",
            f"from_round must be between 1 and {len(parent_rounds)}, the number of "
            f"rounds in attempt {attempt_id}",
        )

    child = Attempt(
        scenario_id=parent.scenario_id,
        parent_attempt_id=parent.id,
        forked_at_round=payload.from_round,
    )
    db.add(child)
    db.flush()  # assigns child.id inside the same transaction
    copies = [
        Round(
            attempt_id=child.id,
            number=r.number,
            user_message=r.user_message,
            counterpart_message=r.counterpart_message,
        )
        for r in parent_rounds
        if r.number < payload.from_round
    ]
    copies.append(
        Round(
            attempt_id=child.id,
            number=payload.from_round,
            user_message=payload.user_message,
        )
    )
    db.add_all(copies)
    db.commit()
    db.refresh(child)
    return to_public(db, child)


@router.post("/attempts/{attempt_id}/close", response_model=AttemptPublic)
def close_attempt(
    attempt_id: int, payload: CloseCreate, db: DbSession
) -> AttemptPublic:
    attempt = get_attempt_or_404(db, attempt_id)
    items = _items_of(db, attempt.scenario_id)

    if payload.outcome == AttemptStatus.DEAL:
        sent = {a.item_id for a in payload.agreed}
        expected = {item.id for item in items}
        if sent != expected:
            _body_error(
                "agreed",
                f"a DEAL needs exactly one value for each item: {sorted(expected)}",
            )

    if attempt.status != AttemptStatus.ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Attempt {attempt_id} is already closed"
        )

    # Walking away without talking is allowed; agreeing without talking is not.
    if payload.outcome == AttemptStatus.DEAL and _round_count(db, attempt_id) == 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} has no rounds yet; send at least one before "
            "agreeing",
        )

    by_id = {item.id: item for item in items}
    agreed: list[AgreedItem] = payload.agreed
    if not all(_within_limit(by_id[a.item_id], a.value) for a in agreed):
        raise HTTPException(status.HTTP_409_CONFLICT, TERMS_REFUSED)

    db.add_all(
        AgreedValue(attempt_id=attempt_id, item_id=a.item_id, value=a.value)
        for a in agreed
    )
    attempt.status = payload.outcome
    attempt.closed_at = utc_now()
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return to_public(db, attempt)


@router.get("/attempts/{attempt_id}/outcome", response_model=list[OutcomePublic])
def read_outcome(attempt_id: int, db: DbSession) -> list[OutcomePublic]:
    """One entry per item, in position order. The only place limits are shown."""
    attempt = get_attempt_or_404(db, attempt_id)
    if attempt.status == AttemptStatus.ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} is still ACTIVE; close it to see the outcome",
        )
    agreed = {
        row.item_id: row.value
        for row in db.exec(
            select(AgreedValue).where(AgreedValue.attempt_id == attempt_id)
        ).all()
    }
    results = []
    for item in _items_of(db, attempt.scenario_id):
        direction = Direction(item.direction)
        value = agreed.get(item.id)
        verdict = item_verdict(
            item.start_value, item.target_value, item.hidden_limit, value, direction
        )
        if verdict is ItemVerdict.NO_DEAL:
            gap = None
        elif verdict is ItemVerdict.LEFT_ON_TABLE:
            gap = abs(item.hidden_limit - value)
        else:
            gap = 0.0
        results.append(
            OutcomePublic(
                item_id=item.id,
                name=item.name,
                unit=item.unit,
                direction=direction,
                start_value=item.start_value,
                target_value=item.target_value,
                agreed=value,
                hidden_limit=item.hidden_limit,
                verdict=verdict,
                gap_to_limit=gap,
                target_was_reachable=is_better_or_equal(
                    item.hidden_limit, item.target_value, direction
                ),
            )
        )
    return results


@router.delete("/attempts/{attempt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attempt(attempt_id: int, db: DbSession) -> None:
    attempt = get_attempt_or_404(db, attempt_id)
    has_fork = db.exec(
        select(Attempt.id).where(Attempt.parent_attempt_id == attempt_id)
    ).first()
    if has_fork is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} has forks; delete them first",
        )
    for r in _rounds_of(db, [attempt_id]):
        db.delete(r)
    for row in db.exec(
        select(AgreedValue).where(AgreedValue.attempt_id == attempt_id)
    ).all():
        db.delete(row)
    db.flush()  # children go first, so the foreign keys are never violated
    db.delete(attempt)
    db.commit()
