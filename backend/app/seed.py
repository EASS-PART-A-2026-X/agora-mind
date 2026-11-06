from sqlalchemy import Engine
from sqlmodel import Session, select

from app.models import Dilemma, DilemmaCreate

SEED_DILEMMAS: list[dict[str, str]] = [
    {
        "title": "The Trolley Problem",
        "prompt": "A runaway trolley will kill five people unless you pull a lever "
        "that diverts it, killing one person instead. Is it right to pull the lever?",
        "category": "ethics",
    },
    {
        "title": "Free Will and Responsibility",
        "prompt": "If every choice you make is caused by prior events you did not "
        "choose, can you be morally responsible for your actions?",
        "category": "metaphysics",
    },
    {
        "title": "The Ship of Theseus",
        "prompt": "If every plank of a ship is replaced one by one, is it still the "
        "same ship? What makes something remain itself over time?",
        "category": "identity",
    },
    {
        "title": "Lying to Protect Someone",
        "prompt": "Is it ever right to lie, for example to protect a friend from "
        "someone who intends to harm them?",
        "category": "ethics",
    },
]


def seed_dilemmas(engine: Engine) -> int:
    """Insert seed dilemmas whose title is missing. Returns how many were added."""
    with Session(engine) as db:
        existing = set(db.exec(select(Dilemma.title)).all())
        # Table models don't validate, so seed rows go through the create schema
        # like any POST body.
        new = [
            Dilemma(**DilemmaCreate.model_validate(data).model_dump())
            for data in SEED_DILEMMAS
            if data["title"] not in existing
        ]
        db.add_all(new)
        db.commit()
        return len(new)
