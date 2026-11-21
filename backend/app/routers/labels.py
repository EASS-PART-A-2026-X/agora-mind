"""Labels for the set-up's suggestions.

GET /labels: saved labels plus the kind and unit labels used by scenarios.
POST /labels saves one the user confirmed (idempotent per kind, ignoring case),
DELETE /labels/{id} removes a saved one.
"""

from collections.abc import Iterable

from fastapi import APIRouter, HTTPException, Response, status
from sqlmodel import col, select

from app.db import DbSession
from app.models import (
    LabelCreate,
    LabelsPublic,
    SavedLabel,
    SavedLabelPublic,
    Scenario,
    ScenarioItem,
)

router = APIRouter(tags=["labels"])


def _distinct(labels: Iterable[str]) -> list[str]:
    """Non-empty, distinct ignoring case (the first spelling wins), sorted."""
    seen: dict[str, str] = {}
    for label in labels:
        if label:
            seen.setdefault(label.casefold(), label)
    return sorted(seen.values(), key=str.casefold)


@router.get("/labels", response_model=LabelsPublic)
def read_labels(db: DbSession) -> LabelsPublic:
    saved = db.exec(select(SavedLabel).order_by(col(SavedLabel.id))).all()
    kind_used = db.exec(select(Scenario.kind_label).order_by(col(Scenario.id))).all()
    unit_used = db.exec(
        select(ScenarioItem.unit_label).order_by(col(ScenarioItem.id))
    ).all()
    saved_kind = [s.text for s in saved if s.kind == "kind"]
    saved_unit = [s.text for s in saved if s.kind == "unit"]
    return LabelsPublic(
        kind_labels=_distinct([*saved_kind, *kind_used]),
        unit_labels=_distinct([*saved_unit, *unit_used]),
    )


@router.post(
    "/labels",
    response_model=SavedLabelPublic,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "The label was already saved"}},
)
def save_label(
    payload: LabelCreate, db: DbSession, response: Response
) -> SavedLabelPublic:
    # Compared in Python: SQLite's lower() folds ASCII letters only.
    key = payload.text.casefold()
    existing = next(
        (
            label
            for label in db.exec(
                select(SavedLabel).where(SavedLabel.kind == payload.kind)
            ).all()
            if label.text.casefold() == key
        ),
        None,
    )
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return SavedLabelPublic.model_validate(existing)
    label = SavedLabel(kind=payload.kind, text=payload.text)
    db.add(label)
    db.commit()
    db.refresh(label)
    return SavedLabelPublic.model_validate(label)


@router.delete("/labels/{label_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_label(label_id: int, db: DbSession) -> None:
    label = db.get(SavedLabel, label_id)
    if label is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Label {label_id} not found")
    db.delete(label)
    db.commit()
