from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.db import DbSession
from app.models import (
    Dilemma,
    SessionCreate,
    SessionState,
    SessionUpdate,
    SocraticSession,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])

# The only allowed state change is one step forward; COMPLETED is final.
NEXT_STATE = {
    SessionState.TURN_1: SessionState.TURN_2,
    SessionState.TURN_2: SessionState.TURN_3,
    SessionState.TURN_3: SessionState.COMPLETED,
}


def get_session_or_404(db: DbSession, session_id: int) -> SocraticSession:
    session = db.get(SocraticSession, session_id)
    if session is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Session {session_id} not found"
        )
    return session


@router.post("", response_model=SocraticSession, status_code=status.HTTP_201_CREATED)
def create_session(payload: SessionCreate, db: DbSession) -> SocraticSession:
    if db.get(Dilemma, payload.dilemma_id) is None:
        # Same shape as FastAPI's validation errors, so clients handle one 422 format.
        # Literal 422: Starlette renamed the constant; no single name works everywhere.
        raise HTTPException(
            422,
            [
                {
                    "loc": ["body", "dilemma_id"],
                    "msg": f"Dilemma {payload.dilemma_id} does not exist",
                    "type": "value_error",
                }
            ],
        )
    session = SocraticSession(**payload.model_dump())
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.get("", response_model=list[SocraticSession])
def list_sessions(db: DbSession) -> list[SocraticSession]:
    return list(db.exec(select(SocraticSession).order_by(SocraticSession.id)).all())


@router.get("/{session_id}", response_model=SocraticSession)
def read_session(session_id: int, db: DbSession) -> SocraticSession:
    return get_session_or_404(db, session_id)


@router.patch("/{session_id}", response_model=SocraticSession)
def update_session(
    session_id: int, payload: SessionUpdate, db: DbSession
) -> SocraticSession:
    session = get_session_or_404(db, session_id)
    if session.state == SessionState.COMPLETED:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Session {session_id} is COMPLETED and can no longer change",
        )
    next_state = NEXT_STATE[session.state]
    if payload.state is not None and payload.state != next_state:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Cannot move session {session_id} from {session.state} "
            f"to {payload.state}; the only allowed next state is {next_state}",
        )
    session.sqlmodel_update(payload.model_dump(exclude_unset=True))
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: int, db: DbSession) -> None:
    session = get_session_or_404(db, session_id)
    db.delete(session)
    db.commit()
