"""Attempts: one practice run of a scenario, made of numbered rounds.

History is immutable. Rounds are append-only: there is no PATCH or DELETE for a
single round. To "edit" a past answer, fork the attempt from that round; the
parent stays exactly as it was.

Every round stores the user's message, the counterpart's reply and its offer for
each item. Until the AI service exists (EX3) the reply comes from the scripted
counterpart in app.counterpart; the backend owns every rule either way. A DEAL
accepts the latest offers, so a deal is always one the counterpart offered.
"""

from collections.abc import Sequence
from typing import Annotated, NoReturn

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select

from app.counterpart import format_offers, scripted_message, scripted_offer
from app.db import DbSession
from app.limits import is_better_or_equal, item_verdict
from app.models import (
    MAX_ROUNDS,
    AgreedValue,
    Attempt,
    AttemptPublic,
    AttemptStatus,
    CloseCreate,
    Direction,
    ForkCreate,
    ItemVerdict,
    OfferPublic,
    OutcomePublic,
    Round,
    RoundCreate,
    RoundOffer,
    RoundPublic,
    Scenario,
    ScenarioItem,
    utc_now,
)
from app.routers.scenarios import get_scenario_or_404

router = APIRouter(tags=["attempts"])

# Deliberately generic: it must never hint at where the limit is.
TERMS_REFUSED = "The counterpart would not agree to these terms."
NO_OFFER = "There is no offer on the table yet"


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


Offers = dict[int, list[tuple[RoundOffer, ScenarioItem]]]


def _offers_of(db: Session, round_ids: Sequence[int]) -> Offers:
    """Offers per round id with their items, each list in item position order."""
    by_round: Offers = {rid: [] for rid in round_ids}
    rows = db.exec(
        select(RoundOffer, ScenarioItem)
        .join(ScenarioItem, col(ScenarioItem.id) == col(RoundOffer.item_id))
        .where(col(RoundOffer.round_id).in_(round_ids))
        .order_by(col(RoundOffer.round_id), col(ScenarioItem.position))
    ).all()
    for offer, item in rows:
        by_round[offer.round_id].append((offer, item))
    return by_round


def above_floor(item: ScenarioItem, value: float) -> bool:
    """At least as good for the user as the item's walk-away value."""
    return is_better_or_equal(value, item.walk_away_value, Direction(item.direction))


def _round_public(
    r: Round, offers: Sequence[tuple[RoundOffer, ScenarioItem]]
) -> RoundPublic:
    return RoundPublic.model_validate(
        {
            **r.model_dump(),
            "counterpart_offer": [
                OfferPublic(
                    item_id=offer.item_id,
                    value=offer.value,
                    above_floor=above_floor(item, offer.value),
                )
                for offer, item in offers
            ],
        }
    )


def _to_public(
    attempt: Attempt, rounds: Sequence[Round], offers: Offers
) -> AttemptPublic:
    return AttemptPublic.model_validate(
        {
            **attempt.model_dump(),
            "rounds": [_round_public(r, offers[r.id]) for r in rounds],
        }
    )


def to_public(db: Session, attempt: Attempt) -> AttemptPublic:
    rounds = _rounds_of(db, [attempt.id])
    return _to_public(attempt, rounds, _offers_of(db, [r.id for r in rounds]))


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


def _scripted_round(
    db: Session, scenario_id: int, attempt_id: int, number: int, user_message: str
) -> tuple[Round, list[tuple[ScenarioItem, float]]]:
    """A new round with the scripted reply, and its offer for every item."""
    scenario = db.get(Scenario, scenario_id)
    items = _items_of(db, scenario_id)
    offers = [
        (
            item,
            scripted_offer(
                item.start_value,
                item.hidden_limit,
                item.direction,
                item.unit,
                number,
                scenario.difficulty,
            ),
        )
        for item in items
    ]
    message = scripted_message(
        number,
        at_limit=all(value == item.hidden_limit for item, value in offers),
        counterpart=scenario.counterpart,
        user_message=user_message,
        offers_text=format_offers(
            [(i.name, i.unit, v, i.unit_label) for i, v in offers]
        ),
    )
    new_round = Round(
        attempt_id=attempt_id,
        number=number,
        user_message=user_message,
        counterpart_message=message,
    )
    return new_round, offers


def _add_offer_rows(
    db: Session, round_id: int, offers: Sequence[tuple[int, float]]
) -> None:
    db.add_all(
        RoundOffer(round_id=round_id, item_id=item_id, value=value)
        for item_id, value in offers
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
    return _to_public(attempt, [], {})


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
    rounds = _rounds_of(db, list(rounds_by_attempt))
    for r in rounds:
        rounds_by_attempt[r.attempt_id].append(r)
    offers = _offers_of(db, [r.id for r in rounds])
    return [_to_public(a, rounds_by_attempt[a.id], offers) for a in attempts]


@router.get("/attempts/{attempt_id}", response_model=AttemptPublic)
def read_attempt(attempt_id: int, db: DbSession) -> AttemptPublic:
    return to_public(db, get_attempt_or_404(db, attempt_id))


@router.post(
    "/attempts/{attempt_id}/rounds",
    response_model=RoundPublic,
    status_code=status.HTTP_201_CREATED,
)
def add_round(attempt_id: int, payload: RoundCreate, db: DbSession) -> RoundPublic:
    """Append the next round with the counterpart's reply and offers.

    The server picks the number; the client cannot. The message, the reply and
    the offers are saved in one transaction.
    """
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
    new_round, offers = _scripted_round(
        db, attempt.scenario_id, attempt_id, used + 1, payload.user_message
    )
    db.add(new_round)
    try:
        db.flush()  # assigns new_round.id inside the same transaction
        _add_offer_rows(db, new_round.id, [(item.id, v) for item, v in offers])
        db.commit()
    except IntegrityError:
        # Two requests raced for the same number; the unique constraint caught it.
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} changed meanwhile; reload it and try again",
        ) from None
    db.refresh(new_round)
    return _round_public(new_round, _offers_of(db, [new_round.id])[new_round.id])


@router.post(
    "/attempts/{attempt_id}/fork",
    response_model=AttemptPublic,
    status_code=status.HTTP_201_CREATED,
)
def fork_attempt(attempt_id: int, payload: ForkCreate, db: DbSession) -> AttemptPublic:
    """A new ACTIVE attempt on the same scenario (so the same hidden limits).

    It copies rounds 1..from_round-1 with both messages and their offers, then
    adds round from_round with the new user_message and a fresh scripted reply.
    The parent is never modified.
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

    kept = [r for r in parent_rounds if r.number < payload.from_round]
    parent_offers = _offers_of(db, [r.id for r in kept])
    for r in kept:
        copy = Round(
            attempt_id=child.id,
            number=r.number,
            user_message=r.user_message,
            counterpart_message=r.counterpart_message,
        )
        db.add(copy)
        db.flush()
        _add_offer_rows(
            db, copy.id, [(o.item_id, o.value) for o, _ in parent_offers[r.id]]
        )

    new_round, offers = _scripted_round(
        db, parent.scenario_id, child.id, payload.from_round, payload.user_message
    )
    db.add(new_round)
    db.flush()
    _add_offer_rows(db, new_round.id, [(item.id, v) for item, v in offers])
    db.commit()
    db.refresh(child)
    return to_public(db, child)


@router.post("/attempts/{attempt_id}/close", response_model=AttemptPublic)
def close_attempt(
    attempt_id: int, payload: CloseCreate, db: DbSession
) -> AttemptPublic:
    """NO_DEAL walks away. DEAL accepts the counterpart's latest offers.

    Order of checks: body (422), already closed (409), no offer yet (409), then
    the limits (409). The last one is a defensive guard: scripted offers are
    never beyond the limit, but the agreed values must hold whatever proposed them.
    """
    attempt = get_attempt_or_404(db, attempt_id)
    if attempt.status != AttemptStatus.ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Attempt {attempt_id} is already closed"
        )

    agreed: list[RoundOffer] = []
    if payload.outcome == AttemptStatus.DEAL:
        latest = db.exec(
            select(Round)
            .where(Round.attempt_id == attempt_id)
            .order_by(col(Round.number).desc())
        ).first()
        items = _items_of(db, attempt.scenario_id)
        agreed = (
            [offer for offer, _ in _offers_of(db, [latest.id])[latest.id]]
            if latest
            else []
        )
        # A round saved before offers existed has none: nothing to accept either.
        if {o.item_id for o in agreed} != {item.id for item in items}:
            raise HTTPException(status.HTTP_409_CONFLICT, NO_OFFER)
        by_id = {item.id: item for item in items}
        if not all(_within_limit(by_id[o.item_id], o.value) for o in agreed):
            raise HTTPException(status.HTTP_409_CONFLICT, TERMS_REFUSED)

    db.add_all(
        AgreedValue(attempt_id=attempt_id, item_id=o.item_id, value=o.value)
        for o in agreed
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
                unit_label=item.unit_label,
                direction=direction,
                start_value=item.start_value,
                target_value=item.target_value,
                walk_away_value=item.walk_away_value,
                agreed=value,
                above_floor=None if value is None else above_floor(item, value),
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
    rounds = _rounds_of(db, [attempt_id])
    for offers in _offers_of(db, [r.id for r in rounds]).values():
        for row, _ in offers:
            db.delete(row)
    for row in db.exec(
        select(AgreedValue).where(AgreedValue.attempt_id == attempt_id)
    ).all():
        db.delete(row)
    db.flush()  # offers and agreed values go before the rows they point to
    for r in rounds:
        db.delete(r)
    db.flush()  # rounds go before the attempt, so the foreign keys hold
    db.delete(attempt)
    db.commit()
