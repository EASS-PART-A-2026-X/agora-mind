"""GET /labels: the kind and unit labels already in use, for suggestions."""

from collections.abc import Iterable

from fastapi import APIRouter
from sqlmodel import col, select

from app.db import DbSession
from app.models import LabelsPublic, Scenario, ScenarioItem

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
    kind_labels = db.exec(select(Scenario.kind_label).order_by(col(Scenario.id))).all()
    unit_labels = db.exec(
        select(ScenarioItem.unit_label).order_by(col(ScenarioItem.id))
    ).all()
    return LabelsPublic(
        kind_labels=_distinct(kind_labels), unit_labels=_distinct(unit_labels)
    )
