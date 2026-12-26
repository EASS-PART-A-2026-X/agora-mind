"""Attempts: one practice run of a scenario, made of numbered rounds.

History is immutable. Rounds are append-only: there is no PATCH or DELETE for a
single round. To "edit" a past answer, fork the attempt from that round; the
parent stays exactly as it was.

Every round stores the user's message, the counterpart's reply and its offer for
each item. The offers come from app.counterpart: a ladder of steps. Round 1
offers the start values; from round 2 a round climbs one step when the
argument moved the counterpart. The AI service's /assess rates the argument;
the backend alone decides (MOVE_CHANCE and a hashed roll) whether that moves
the offer. The words come only from /reply (online-only: no scripted reply,
and without the AI service a round or a fork is a 503 and nothing is written).
The backend owns every rule either way. A DEAL accepts the latest offers, so a
deal is always one the counterpart offered.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, NoReturn

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select

from app.ai_client import AIClient, AIClientDep
from app.analytics import TrackerDep
from app.counterpart import (
    Reaction,
    climbed,
    counterpart_offer,
    decide_move,
    format_offers,
    move_roll,
    reaction_for,
    steps_earned,
)
from app.db import DbSession
from app.limits import above_floor, is_better_or_equal, item_verdict
from app.models import (
    MAX_ROUNDS,
    AgreedValue,
    Assessment,
    Attempt,
    AttemptFeedback,
    AttemptPublic,
    AttemptStatus,
    CloseCreate,
    ClosedAttemptPublic,
    Difficulty,
    Direction,
    ForkCreate,
    HistoryResult,
    ItemVerdict,
    OfferPublic,
    OutcomePublic,
    ReplySource,
    Round,
    RoundCreate,
    RoundOffer,
    RoundPublic,
    Scenario,
    ScenarioItem,
    ScenarioKind,
    Strength,
    Unit,
    max_rounds_for,
    utc_now,
)
from app.routers.scenarios import get_scenario_or_404, items_by_scenario

router = APIRouter(tags=["attempts"])

# Deliberately generic: it must never hint at where the limit is.
TERMS_REFUSED = "The counterpart would not agree to these terms."
NO_OFFER = "There is no offer on the table yet"

# The kind in words, as the AI service reads it (OTHER uses its kind_label).
KIND_WORDS = {
    ScenarioKind.JOB_TERMS: "Job terms",
    ScenarioKind.PURCHASE: "Purchase",
    ScenarioKind.FREELANCE: "Freelance",
}
# How many earlier rounds /reply sees. The contract allows 9, so send all 9:
# with fewer the boss forgets the user's case by round 6, and a retry
# re-sends all of it (Lecture 9).
HISTORY_TURNS = 9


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


def _active_attempt_or_error(db: Session, attempt_id: int) -> Attempt:
    """The attempt, if it exists (404) and still takes rounds (409)."""
    attempt = get_attempt_or_404(db, attempt_id)
    if attempt.status != AttemptStatus.ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} is {attempt.status} and takes no more rounds",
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
    attempt: Attempt,
    rounds: Sequence[Round],
    offers: Offers,
    results: list[HistoryResult] | None = None,
    max_rounds: int = MAX_ROUNDS,
) -> AttemptPublic:
    data = attempt.model_dump()
    data["max_rounds"] = max_rounds
    data["rounds"] = [_round_public(r, offers[r.id]) for r in rounds]
    if results is not None:
        return ClosedAttemptPublic(**data, results=results)
    return AttemptPublic.model_validate(data)


def _scenario_max_rounds(db: Session, scenario_id: int) -> int:
    """The try length for this scenario's difficulty (Easy 3, Medium 5,
    Hard 10)."""
    scenario = db.get(Scenario, scenario_id)
    return max_rounds_for(scenario.difficulty) if scenario else MAX_ROUNDS


def to_public(db: Session, attempt: Attempt) -> AttemptPublic:
    rounds = _rounds_of(db, [attempt.id])
    return _to_public(
        attempt,
        rounds,
        _offers_of(db, [r.id for r in rounds]),
        max_rounds=_scenario_max_rounds(db, attempt.scenario_id),
    )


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


@dataclass(frozen=True)
class ItemFacts:
    """What the round needs of one item, as plain values."""

    id: int
    name: str
    unit: Unit
    unit_label: str
    direction: Direction
    start_value: float
    hidden_limit: float


@dataclass(frozen=True)
class RoundInputs:
    """Everything read from the database before the AI calls: plain values
    only, no ORM objects, so the session can be closed while the AI service
    thinks. The AI requests built from it never hold a hidden limit."""

    scenario_id: int
    number: int
    user_message: str
    counterpart: str
    counterpart_role: str
    counterpart_traits: list[str]
    kind_words: str
    difficulty: Difficulty
    items: list[ItemFacts]  # in item position order
    history: list[dict[str, str]]  # the last HISTORY_TURNS rounds
    earlier_steps: int  # earlier rounds of this attempt that climbed
    previous_offers_text: str  # the last round's offers, "" if none


@dataclass(frozen=True)
class PlannedRound:
    """A round decided after /assess and before /reply."""

    number: int
    user_message: str
    offers: list[tuple[int, float]]  # (item_id, value) in item position order
    assessment: Assessment
    argument_strength: Strength | None
    argument_moved: bool
    concession_steps: int
    reply_request: dict[str, Any]  # the /reply body: never a hidden limit


def _changed_meanwhile(attempt_id: int) -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        f"Attempt {attempt_id} changed while you were waiting. Reload the page.",
    )


def _read_round_inputs(
    db: Session,
    scenario_id: int,
    number: int,
    user_message: str,
    earlier: Sequence[Round],
) -> RoundInputs:
    """The database work for a new round. `earlier` are the rounds before it,
    in order (for a fork: the copied ones)."""
    scenario = db.get(Scenario, scenario_id)
    items = [
        ItemFacts(
            id=item.id,
            name=item.name,
            unit=Unit(item.unit),
            unit_label=item.unit_label,
            direction=Direction(item.direction),
            start_value=item.start_value,
            hidden_limit=item.hidden_limit,
        )
        for item in _items_of(db, scenario_id)
    ]
    previous_offers_text = ""
    if earlier:
        last = earlier[-1]
        previous_offers_text = format_offers(
            [
                (item.name, item.unit, offer.value, item.unit_label)
                for offer, item in _offers_of(db, [last.id])[last.id]
            ]
        )
    return RoundInputs(
        scenario_id=scenario_id,
        number=number,
        user_message=user_message,
        counterpart=scenario.counterpart,
        counterpart_role=scenario.counterpart_role,
        counterpart_traits=list(scenario.counterpart_traits),
        kind_words=KIND_WORDS.get(ScenarioKind(scenario.kind), scenario.kind_label),
        difficulty=Difficulty(scenario.difficulty),
        items=items,
        history=[
            {"user": r.user_message, "counterpart": (r.counterpart_message or "")[:400]}
            for r in list(earlier)[-HISTORY_TURNS:]
        ],
        # Round 1 never climbs, even a row older code saved with the SQL default.
        earlier_steps=sum(
            r.concession_steps
            if r.concession_steps is not None
            else int(climbed(r.assessment, r.argument_moved))
            for r in earlier
            if r.number > 1
        ),
        previous_offers_text=previous_offers_text,
    )


def _offers_at(inputs: RoundInputs, steps: int) -> list[tuple[ItemFacts, float]]:
    return [
        (
            item,
            counterpart_offer(
                item.start_value,
                item.hidden_limit,
                item.direction,
                item.unit,
                steps,
                inputs.difficulty,
            ),
        )
        for item in inputs.items
    ]


def _assess(ai: AIClient, inputs: RoundInputs) -> tuple[Assessment, Strength | None]:
    """Round 1: "none". Every offer already at its limit (nothing left to
    earn): "skipped". No offers on the last round to show (a database from
    before offers existed): "unavailable" without a call. Otherwise /assess
    decides; a 502 from it rates the message WEAK (note 10), never "invalid".
    A failed /assess call raises 503 (see app.ai_client); without
    the AI service at all it raises 503 before any call."""
    if inputs.number < 2:
        return Assessment.none, None
    current = _offers_at(inputs, inputs.earlier_steps)
    if all(value == item.hidden_limit for item, value in current):
        return Assessment.skipped, None
    if not inputs.previous_offers_text:
        return Assessment.unavailable, None
    return ai.assess(_assess_request(inputs))


# How much of a very long message the AI service is sent: the stored
# message is never cut, only what the model reads.
AI_MESSAGE_CHARS = 1000


def _assess_request(inputs: RoundInputs) -> dict[str, Any]:
    """The /assess body: words and what the user has already seen. Never a
    hidden limit, a floor, a target or anything derived from them. Round 5:
    the counterpart's own words are stripped from the history — the rating
    judges the user's message and whether it repeats an earlier one, so
    only the user's messages are needed, and sending the counterpart's
    replies again would double the prompt for no signal."""
    return {
        "counterpart": inputs.counterpart,
        "counterpart_role": inputs.counterpart_role,
        "counterpart_traits": inputs.counterpart_traits,
        "kind_label": inputs.kind_words,
        "difficulty": str(inputs.difficulty),
        "round_number": inputs.number,
        "user_message": inputs.user_message[:AI_MESSAGE_CHARS],
        "history": [
            {"user": turn["user"], "counterpart": ""} for turn in inputs.history
        ],
        "offers_on_table": inputs.previous_offers_text,
    }


def _plan_round(ai: AIClient, inputs: RoundInputs) -> PlannedRound:
    """Assess the argument (when allowed), decide the move, compute the offers
    and the /reply request. The words come from the AI service only."""
    assessment, strength = _assess(ai, inputs)
    moved = assessment is Assessment.assessed and decide_move(
        strength,
        inputs.difficulty,
        move_roll(inputs.scenario_id, inputs.number, inputs.user_message),
    )
    # How far the offer moves: a STRONG argument earns two ladder steps, a
    # FAIR one earns one, a WEAK one none — so strong arguments move the
    # offer visibly further, and the ladder's uneven steps keep consecutive
    # moves from looking mechanical. A round saved before assessments
    # existed still climbs one step, as its offers already followed the
    # old schedule.
    if assessment is Assessment.assessed:
        earned = steps_earned(strength, moved)
    else:
        earned = int(climbed(assessment, moved))
    steps = inputs.earlier_steps + earned
    offers = _offers_at(inputs, steps)
    offers_text = format_offers([(i.name, i.unit, v, i.unit_label) for i, v in offers])
    final = all(value == item.hidden_limit for item, value in offers)
    reaction = reaction_for(assessment, strength, moved)
    request = {
        "counterpart": inputs.counterpart,
        "counterpart_role": inputs.counterpart_role,
        "counterpart_traits": inputs.counterpart_traits,
        "kind_label": inputs.kind_words,
        "difficulty": str(inputs.difficulty),
        "round_number": inputs.number,
        "final": final,
        "user_message": inputs.user_message[:AI_MESSAGE_CHARS],
        "history": inputs.history,
        "offers_text": offers_text,
    }
    if reaction is not Reaction.NONE:  # omitted otherwise: round 1 is unchanged
        request["reaction"] = str(reaction)
    return PlannedRound(
        number=inputs.number,
        user_message=inputs.user_message,
        offers=[(item.id, value) for item, value in offers],
        assessment=assessment,
        argument_strength=strength,
        argument_moved=moved,
        concession_steps=earned,
        reply_request=request,
    )


def _reply_for(ai: AIClient, planned: PlannedRound) -> tuple[str, ReplySource]:
    """The AI service's words. A failed /reply call raises 503 and nothing
    is written; a 502 (the model's words failed validation) falls back to
    the safe reply inside app.ai_client, so the round still goes through
    (note 10)."""
    return ai.reply(planned.reply_request), ReplySource.ai


def _write_round(
    db: Session,
    attempt_id: int,
    planned: PlannedRound,
    message: str,
    source: ReplySource,
) -> Round:
    new_round = Round(
        attempt_id=attempt_id,
        number=planned.number,
        user_message=planned.user_message,
        counterpart_message=message,
        reply_source=source,
        assessment=planned.assessment,
        argument_strength=planned.argument_strength,
        argument_moved=planned.argument_moved,
        concession_steps=planned.concession_steps,
    )
    db.add(new_round)
    db.flush()  # assigns new_round.id inside the same transaction
    _add_offer_rows(db, new_round.id, planned.offers)
    return new_round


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
def create_attempt(scenario_id: int, db: DbSession, track: TrackerDep) -> AttemptPublic:
    get_scenario_or_404(db, scenario_id)
    attempt = Attempt(scenario_id=scenario_id)
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    track("attempt_started")
    return _to_public(attempt, [], {}, max_rounds=_scenario_max_rounds(db, scenario_id))


@router.get("/attempts", response_model=list[ClosedAttemptPublic | AttemptPublic])
def list_attempts(
    db: DbSession,
    scenario_id: int | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    include_results: bool = False,
) -> list[AttemptPublic]:
    """Optionally include compact results for closed tries on this page."""
    query = select(Attempt, Scenario.difficulty).join(
        Scenario, Scenario.id == Attempt.scenario_id
    )
    if scenario_id is not None:
        query = query.where(Attempt.scenario_id == scenario_id)
    rows = db.exec(query.order_by(col(Attempt.id)).offset(offset).limit(limit)).all()
    attempts = [a for a, _ in rows]
    limits = {a.id: max_rounds_for(d) for a, d in rows}
    rounds_by_attempt: dict[int, list[Round]] = {a.id: [] for a in attempts}
    rounds = _rounds_of(db, list(rounds_by_attempt))
    for r in rounds:
        rounds_by_attempt[r.attempt_id].append(r)
    offers = _offers_of(db, [r.id for r in rounds])
    results = _history_results(db, attempts) if include_results else {}
    return [
        _to_public(
            a,
            rounds_by_attempt[a.id],
            offers,
            results.get(a.id),
            max_rounds=limits.get(a.id, MAX_ROUNDS),
        )
        for a in attempts
    ]


@router.get("/attempts/{attempt_id}", response_model=AttemptPublic)
def read_attempt(attempt_id: int, db: DbSession) -> AttemptPublic:
    return to_public(db, get_attempt_or_404(db, attempt_id))


@router.post(
    "/attempts/{attempt_id}/rounds",
    response_model=RoundPublic,
    status_code=status.HTTP_201_CREATED,
)
def add_round(
    attempt_id: int,
    payload: RoundCreate,
    db: DbSession,
    ai: AIClientDep,
    track: TrackerDep,
) -> RoundPublic:
    """Append the next round with the counterpart's reply and offers.

    The server picks the number; the client cannot. The database work comes
    first; then, with no transaction or connection held, the AI service rates
    the argument, the backend decides the move and the offers, and the AI
    service writes the words. Without the AI service, or on a failed AI call,
    the round is a 503 and writes nothing — except a 502 from /reply, which
    falls back to the safe reply, and a 502 from /assess, which rates the
    message WEAK (note 10). The message, the reply, the offers, reply_source
    and the assessment are then saved in one new transaction.
    """
    attempt = _active_attempt_or_error(db, attempt_id)
    earlier = _rounds_of(db, [attempt_id])
    used = len(earlier)
    limit = _scenario_max_rounds(db, attempt.scenario_id)
    if used >= limit:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} already has {limit} rounds; close it",
        )
    inputs = _read_round_inputs(
        db, attempt.scenario_id, used + 1, payload.user_message, earlier
    )
    db.close()  # end the read: nothing is held while the AI service answers

    planned = _plan_round(ai, inputs)
    message, source = _reply_for(ai, planned)

    # A new transaction. The attempt may have been closed, deleted or given
    # another round while we waited.
    _active_attempt_or_error(db, attempt_id)
    if _round_count(db, attempt_id) != used:
        raise _changed_meanwhile(attempt_id)
    try:
        new_round = _write_round(db, attempt_id, planned, message, source)
        db.commit()
    except IntegrityError:
        # Two requests raced for the same number; the unique constraint caught it.
        db.rollback()
        raise _changed_meanwhile(attempt_id) from None
    db.refresh(new_round)
    track(
        "round_sent",
        round_number=new_round.number,
        reply_source=str(source),
        assessment=str(planned.assessment),
        argument_moved=planned.argument_moved,
        argument_strength=(
            None
            if planned.argument_strength is None
            else str(planned.argument_strength)
        ),
    )
    return _round_public(new_round, _offers_of(db, [new_round.id])[new_round.id])


@router.post(
    "/attempts/{attempt_id}/fork",
    response_model=AttemptPublic,
    status_code=status.HTTP_201_CREATED,
)
def fork_attempt(
    attempt_id: int,
    payload: ForkCreate,
    db: DbSession,
    ai: AIClientDep,
    track: TrackerDep,
) -> AttemptPublic:
    """A new ACTIVE attempt on the same scenario (so the same hidden limits).

    It copies rounds 1..from_round-1 with both messages, their offers, their
    reply_source and their assessment (so their climbs count), then adds
    round from_round with the new user_message, assessed like any round, a fresh
    reply from the AI service and its offer. A failed AI call is a 503 or a 502
    and creates nothing. The parent is never modified. As for a round, the
    parent is checked again after the AI calls:
    if it was deleted, closed or given another round while we waited, the fork
    is a 409 and creates nothing (a parent already closed when the fork
    started stays forkable).
    """
    parent = get_attempt_or_404(db, attempt_id)
    parent_rounds = _rounds_of(db, [attempt_id])
    parent_status = parent.status
    parent_round_count = len(parent_rounds)
    if payload.from_round > len(parent_rounds):
        _body_error(
            "from_round",
            f"from_round must be between 1 and {len(parent_rounds)}, the number of "
            f"rounds in attempt {attempt_id}",
        )
    scenario_id = parent.scenario_id
    kept = [r for r in parent_rounds if r.number < payload.from_round]
    parent_offers = _offers_of(db, [r.id for r in kept])
    copies = [
        (
            Round(
                number=r.number,
                user_message=r.user_message,
                counterpart_message=r.counterpart_message,
                reply_source=r.reply_source,
                assessment=r.assessment,
                argument_strength=r.argument_strength,
                argument_moved=r.argument_moved,
                concession_steps=r.concession_steps,
            ),
            [(o.item_id, o.value) for o, _ in parent_offers[r.id]],
        )
        for r in kept
    ]
    inputs = _read_round_inputs(
        db, scenario_id, payload.from_round, payload.user_message, kept
    )
    db.close()  # end the read: nothing is held while the AI service answers

    planned = _plan_round(ai, inputs)
    message, source = _reply_for(ai, planned)

    # A new transaction. The parent may have been deleted, closed or given
    # another round while we waited; a parent that was already closed when the
    # fork started stays forkable, so what is checked is that nothing changed.
    parent_now = get_attempt_or_404(db, attempt_id)  # deleted while we waited?
    if (
        parent_now.status != parent_status
        or _round_count(db, attempt_id) != parent_round_count
    ):
        raise _changed_meanwhile(attempt_id)
    child = Attempt(
        scenario_id=scenario_id,
        parent_attempt_id=attempt_id,
        forked_at_round=payload.from_round,
    )
    db.add(child)
    db.flush()  # assigns child.id inside the same transaction
    for copy, offers in copies:
        copy.attempt_id = child.id
        db.add(copy)
        db.flush()
        _add_offer_rows(db, copy.id, offers)
    _write_round(db, child.id, planned, message, source)
    db.commit()
    db.refresh(child)
    track("attempt_forked")
    return to_public(db, child)


@router.post("/attempts/{attempt_id}/close", response_model=AttemptPublic)
def close_attempt(
    attempt_id: int, payload: CloseCreate, db: DbSession, track: TrackerDep
) -> AttemptPublic:
    """NO_DEAL walks away. DEAL accepts the counterpart's latest offers.

    Order of checks: body (422), already closed (409), no offer yet (409), then
    the limits (409). The last one is a defensive guard: offers are never
    beyond the limit, but the agreed values must hold whatever proposed them.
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
    public = to_public(db, attempt)
    track(
        "attempt_closed",
        outcome=str(attempt.status),
        rounds_used=public.rounds_used,
        verdicts=[str(row.verdict) for row in read_outcome(attempt_id, db)],
    )
    return public


def _agreed_values(
    db: Session, attempt_ids: Sequence[int]
) -> dict[int, dict[int, float]]:
    values: dict[int, dict[int, float]] = {aid: {} for aid in attempt_ids}
    for row in db.exec(
        select(AgreedValue).where(col(AgreedValue.attempt_id).in_(attempt_ids))
    ):
        values[row.attempt_id][row.item_id] = row.value
    return values


def _result(item: ScenarioItem, value: float | None) -> HistoryResult:
    verdict = item_verdict(
        item.start_value,
        item.target_value,
        item.hidden_limit,
        value,
        Direction(item.direction),
    )
    if verdict is ItemVerdict.NO_DEAL:
        gap = None
    elif verdict is ItemVerdict.LEFT_ON_TABLE:
        gap = abs(item.hidden_limit - value)
    else:
        gap = 0.0
    return HistoryResult(
        item_id=item.id,
        name=item.name,
        unit=item.unit,
        unit_label=item.unit_label,
        agreed=value,
        above_floor=None if value is None else above_floor(item, value),
        verdict=verdict,
        gap_to_limit=gap,
    )


def _history_results(
    db: Session, attempts: Sequence[Attempt]
) -> dict[int, list[HistoryResult]]:
    """Only closed rows, using two queries even for a full page of tries."""
    closed = [a for a in attempts if a.status != AttemptStatus.ACTIVE]
    if not closed:
        return {}
    items = items_by_scenario(db, list({a.scenario_id for a in closed}))
    agreed = _agreed_values(db, [a.id for a in closed])
    return {
        a.id: [
            _result(item, agreed[a.id].get(item.id)) for item in items[a.scenario_id]
        ]
        for a in closed
    }


@router.get("/attempts/{attempt_id}/outcome", response_model=list[OutcomePublic])
def read_outcome(attempt_id: int, db: DbSession) -> list[OutcomePublic]:
    """One entry per item, in position order. The only place limits are shown."""
    attempt = get_attempt_or_404(db, attempt_id)
    if attempt.status == AttemptStatus.ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} is still ACTIVE; close it to see the outcome",
        )
    agreed = _agreed_values(db, [attempt_id])[attempt_id]
    results = []
    for item in _items_of(db, attempt.scenario_id):
        direction = Direction(item.direction)
        result = _result(item, agreed.get(item.id))
        results.append(
            OutcomePublic(
                **result.model_dump(),
                direction=direction,
                start_value=item.start_value,
                target_value=item.target_value,
                walk_away_value=item.walk_away_value,
                hidden_limit=item.hidden_limit,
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
    for row in db.exec(
        select(AttemptFeedback).where(AttemptFeedback.attempt_id == attempt_id)
    ).all():
        db.delete(row)  # its feedback goes too
    db.flush()  # offers, agreed values and feedback go before what they point to
    for r in rounds:
        db.delete(r)
    db.flush()  # rounds go before the attempt, so the foreign keys hold
    db.delete(attempt)
    db.commit()
