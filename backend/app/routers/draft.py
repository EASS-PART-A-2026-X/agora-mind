"""The set-up chat's draft: one row (until accounts exist) that the frontend
saves after every answer, so a set-up survives leaving the page.

The backend keeps `state` as sent (a JSON object of at most 20 KB) and never
reads it.
"""

from fastapi import APIRouter, HTTPException, status
from sqlmodel import Session

from app.db import DbSession
from app.models import DRAFT_ID, DraftPublic, DraftPut, SetupDraft, utc_now

router = APIRouter(prefix="/draft", tags=["draft"])

NO_DRAFT = "There is no draft"


def _draft_or_404(db: Session) -> SetupDraft:
    draft = db.get(SetupDraft, DRAFT_ID)
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_DRAFT)
    return draft


@router.get("", response_model=DraftPublic)
def read_draft(db: DbSession) -> DraftPublic:
    return DraftPublic.model_validate(_draft_or_404(db))


@router.put("", response_model=DraftPublic)
def save_draft(payload: DraftPut, db: DbSession) -> DraftPublic:
    """Create the draft, or replace it as a whole."""
    draft = db.get(SetupDraft, DRAFT_ID) or SetupDraft(id=DRAFT_ID)
    draft.state = payload.state
    draft.updated_at = utc_now()
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return DraftPublic.model_validate(draft)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(db: DbSession) -> None:
    db.delete(_draft_or_404(db))
    db.commit()
