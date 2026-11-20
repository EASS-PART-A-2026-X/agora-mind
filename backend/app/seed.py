import random
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, select

from app.models import Scenario, ScenarioCreate
from app.routers.scenarios import insert_scenario

SEED_RANDOM_SEED = 42

SEED_SCENARIOS: list[dict[str, Any]] = [
    {
        "title": "Annual salary review",
        "kind": "JOB_TERMS",
        "counterpart": "my manager",
        "context": "Two years in the role, strong reviews, and a competing offer "
        "in hand. The budget cycle closes at the end of the month.",
        "difficulty": "MEDIUM",
        "items": [
            {
                "name": "Monthly salary",
                "unit": "CURRENCY",
                "direction": "MORE",
                "start_value": 18000,
                "target_value": 21000,
            },
            {
                "name": "Vacation days",
                "unit": "DAYS",
                "direction": "MORE",
                "start_value": 12,
                "target_value": 18,
            },
            {
                "name": "Remote days per week",
                "unit": "COUNT",
                "direction": "MORE",
                "start_value": 1,
                "target_value": 3,
            },
        ],
    },
    {
        "title": "Buying a used car",
        "kind": "PURCHASE",
        "counterpart": "the seller",
        "context": "A five-year-old hatchback, 90,000 km, listed for three weeks. "
        "Two similar cars nearby are cheaper but older.",
        "difficulty": "EASY",
        "items": [
            {
                "name": "Price",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 62000,
                "target_value": 54000,
            },
            {
                "name": "Warranty months",
                "unit": "COUNT",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 6,
            },
        ],
    },
    {
        "title": "Website redesign quote",
        "kind": "FREELANCE",
        "counterpart": "the client",
        "context": "A small company wants a new site in eight weeks. They liked "
        "your portfolio but say the budget is tight.",
        "difficulty": "HARD",
        "items": [
            {
                "name": "Hourly rate",
                "unit": "CURRENCY",
                "direction": "MORE",
                "start_value": 250,
                "target_value": 320,
            },
            {
                "name": "Payment terms",
                "unit": "DAYS",
                "direction": "LESS",
                "start_value": 60,
                "target_value": 30,
            },
            {
                "name": "Upfront deposit",
                "unit": "PERCENT",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 30,
            },
        ],
    },
]


def seed_scenarios(engine: Engine) -> int:
    """Insert seed scenarios whose title is missing. Returns how many were added.

    One random.Random(42) draws the limits for every seed row in a fixed order,
    including rows that already exist, so a re-added seed gets the same limits.
    """
    rng = random.Random(SEED_RANDOM_SEED)
    with Session(engine) as db:
        existing = set(db.exec(select(Scenario.title)).all())
        added = 0
        for row in SEED_SCENARIOS:
            payload = ScenarioCreate.model_validate(row)
            # Each seed gets its own Random, derived from the shared one.
            row_rng = random.Random(rng.getrandbits(64))
            if payload.title in existing:
                continue
            insert_scenario(db, payload, row_rng)
            added += 1
        return added
