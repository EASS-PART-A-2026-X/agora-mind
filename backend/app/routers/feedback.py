"""Coach feedback on a closed attempt (CLAUDE.md, "Feedback").

The backend builds the request from the attempt as words and formatted numbers
(never the hidden limit or the gap to it), asks the AI service with no
transaction or connection held, validates the answer, and stores it, replacing
an earlier one. Nothing is stored on a failure.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.ai_client import AIClientDep
from app.analytics import TrackerDep
from app.counterpart import format_offers
from app.db import DbSession
from app.limits import item_verdict
from app.models import (
    AgreedValue,
    ArgumentPriority,
    AttemptFeedback,
    AttemptStatus,
    Direction,
    FeedbackPublic,
    Scenario,
    ScenarioKind,
    format_value,
    utc_now,
)
from app.routers.arguments import arguments_of
from app.routers.attempts import (
    KIND_WORDS,
    _items_of,
    _offers_of,
    _rounds_of,
    get_attempt_or_404,
)

router = APIRouter(tags=["feedback"])

# The AI service's limits for text it reads back (CLAUDE.md, POST /feedback).
MAX_COUNTERPART_MESSAGE = 400
MAX_OFFERS_TEXT = 500


def _feedback_request(db: Session, attempt_id: int) -> dict[str, Any]:
    """The /feedback body for a closed attempt with rounds. Plain values only."""
    attempt = get_attempt_or_404(db, attempt_id)
    if attempt.status == AttemptStatus.ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attempt {attempt_id} is still ACTIVE; close it to get feedback",
        )
    rounds = _rounds_of(db, [attempt_id])
    if not rounds:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Attempt {attempt_id} has no rounds to review"
        )
    scenario = db.get(Scenario, attempt.scenario_id)
    items = _items_of(db, attempt.scenario_id)
    agreed = {
        row.item_id: row.value
        for row in db.exec(
            select(AgreedValue).where(AgreedValue.attempt_id == attempt_id)
        ).all()
    }

    def shown(item, value: float) -> str:
        return format_value(value, item.unit, item.unit_label)

    feedback_items = []
    for item in items:
        value = agreed.get(item.id)
        verdict = item_verdict(  # the hidden limit stays here; only the verdict goes
            item.start_value,
            item.target_value,
            item.hidden_limit,
            value,
            Direction(item.direction),
        )
        feedback_items.append(
            {
                "name": item.name,
                "direction": str(item.direction),
                "now_text": shown(item, item.start_value),
                "floor_text": shown(item, item.walk_away_value),
                "target_text": shown(item, item.target_value),
                "agreed_text": "" if value is None else shown(item, value),
                "verdict": str(verdict),
            }
        )
    arguments = arguments_of(db, attempt.scenario_id)
    names = {item.id: item for item in items}
    offers = _offers_of(db, [r.id for r in rounds])
    feedback_rounds = []
    for rnd in rounds:
        offers_text = format_offers(
            [
                (item.name, item.unit, o.value, item.unit_label)
                for o, _ in offers.get(rnd.id, [])
                for item in [names[o.item_id]]
            ]
        )
        feedback_rounds.append(
            {
                "number": rnd.number,
                "user_message": rnd.user_message,
                # "" for a round saved before offers existed.
                "counterpart_message": (rnd.counterpart_message or "")[
                    :MAX_COUNTERPART_MESSAGE
                ],
                "offers_text": offers_text[:MAX_OFFERS_TEXT],
                # An older round has what the upgrade gave it: "none" (round
                # 1) or "unavailable", then null and false.
                "assessment": str(rnd.assessment),
                "argument_strength": (
                    None
                    if rnd.argument_strength is None
                    else str(rnd.argument_strength)
                ),
                "moved": rnd.argument_moved,
            }
        )
    return {
        "counterpart": scenario.counterpart,
        "kind_label": KIND_WORDS.get(ScenarioKind(scenario.kind), scenario.kind_label),
        "difficulty": str(scenario.difficulty),
        "outcome": str(attempt.status),
        "items": feedback_items,
        "arguments": [
            {"text": a.text, "main": a.priority == ArgumentPriority.LEAD}
            for a in arguments
        ],
        "rounds": feedback_rounds,
    }


def _public(row: AttemptFeedback) -> FeedbackPublic:
    return FeedbackPublic(
        **row.review,
        attempt_id=row.attempt_id,
        model=row.model,
        created_at=row.created_at,
    )


def _find(db: Session, attempt_id: int) -> AttemptFeedback | None:
    return db.exec(
        select(AttemptFeedback).where(AttemptFeedback.attempt_id == attempt_id)
    ).first()


@router.post(
    "/attempts/{attempt_id}/feedback",
    response_model=FeedbackPublic,
    status_code=status.HTTP_201_CREATED,
)
def write_feedback(
    attempt_id: int, db: DbSession, ai: AIClientDep, track: TrackerDep
) -> FeedbackPublic:
    """Ask the AI service for a review of a closed attempt and store it."""
    request = _feedback_request(db, attempt_id)
    db.close()  # end the read: nothing is held while the coach writes

    try:
        answer = ai.feedback(request)  # 503 / 502 on failure; nothing stored then
    except HTTPException as exc:
        result = "unavailable" if exc.status_code == 503 else "invalid"
        track("feedback_requested", result=result)
        raise

    get_attempt_or_404(db, attempt_id)  # deleted while we waited?
    review = answer.model_dump(include={"rounds", "strengths", "missed", "next_try"})
    for attempt_write in (1, 2):
        row = _find(db, attempt_id)
        if row is None:
            row = AttemptFeedback(attempt_id=attempt_id, review=review, model="")
        row.review = review
        row.model = answer.model
        row.created_at = utc_now()
        db.add(row)
        try:
            db.commit()
            break
        except IntegrityError:
            # Another request stored one meanwhile: replace that one instead.
            db.rollback()
            if attempt_write == 2:
                raise
    db.refresh(row)
    track("feedback_requested", result="ok")
    return _public(row)


@router.get("/attempts/{attempt_id}/feedback", response_model=FeedbackPublic)
def read_feedback(attempt_id: int, db: DbSession) -> FeedbackPublic:
    get_attempt_or_404(db, attempt_id)
    row = _find(db, attempt_id)
    if row is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"There is no feedback for attempt {attempt_id} yet",
        )
    return _public(row)
