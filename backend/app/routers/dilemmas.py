from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.db import DbSession
from app.models import Dilemma, DilemmaCreate, DilemmaUpdate, SocraticSession

router = APIRouter(prefix="/dilemmas", tags=["dilemmas"])


def get_dilemma_or_404(db: DbSession, dilemma_id: int) -> Dilemma:
    dilemma = db.get(Dilemma, dilemma_id)
    if dilemma is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Dilemma {dilemma_id} not found"
        )
    return dilemma


@router.post("", response_model=Dilemma, status_code=status.HTTP_201_CREATED)
def create_dilemma(payload: DilemmaCreate, db: DbSession) -> Dilemma:
    dilemma = Dilemma(**payload.model_dump())
    db.add(dilemma)
    db.commit()
    db.refresh(dilemma)
    return dilemma


@router.get("", response_model=list[Dilemma])
def list_dilemmas(db: DbSession) -> list[Dilemma]:
    return list(db.exec(select(Dilemma).order_by(Dilemma.id)).all())


@router.get("/{dilemma_id}", response_model=Dilemma)
def read_dilemma(dilemma_id: int, db: DbSession) -> Dilemma:
    return get_dilemma_or_404(db, dilemma_id)


@router.patch("/{dilemma_id}", response_model=Dilemma)
def update_dilemma(dilemma_id: int, payload: DilemmaUpdate, db: DbSession) -> Dilemma:
    dilemma = get_dilemma_or_404(db, dilemma_id)
    dilemma.sqlmodel_update(payload.model_dump(exclude_unset=True))
    db.add(dilemma)
    db.commit()
    db.refresh(dilemma)
    return dilemma


@router.delete("/{dilemma_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dilemma(dilemma_id: int, db: DbSession) -> None:
    dilemma = get_dilemma_or_404(db, dilemma_id)
    has_sessions = db.exec(
        select(SocraticSession.id).where(SocraticSession.dilemma_id == dilemma_id)
    ).first()
    if has_sessions is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Dilemma {dilemma_id} has sessions; delete them first",
        )
    db.delete(dilemma)
    db.commit()
