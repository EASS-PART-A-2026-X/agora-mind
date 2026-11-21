import random
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, select

from app.models import AppMeta, ArgumentCreate, Scenario, ScenarioCreate, utc_now
from app.routers.arguments import add_argument
from app.routers.scenarios import insert_scenario

SEED_RANDOM_SEED = 42
EXAMPLES_ADDED = "examples_added"  # the AppMeta key set on first start

# The arguments each seed starts with, by title (2 to 4 per seed).
SEED_ARGUMENTS: dict[str, list[dict[str, str]]] = {
    "Annual salary review": [
        {"text": "I have a competing offer in hand.", "priority": "LEAD"},
        {"text": "My last two reviews were rated strong.", "priority": "BACKUP"},
        {"text": "I took over the on-call rota this year.", "priority": "BACKUP"},
    ],
    "Buying a used car": [
        {"text": "Two similar cars nearby are listed for less.", "priority": "LEAD"},
        {"text": "It has been listed for three weeks.", "priority": "BACKUP"},
        {"text": "I can pay in full this week.", "priority": "BACKUP"},
    ],
    "Website redesign quote": [
        {
            "text": "My portfolio has three sites in their industry.",
            "priority": "LEAD",
        },
        {
            "text": "An eight-week deadline means turning down other work.",
            "priority": "BACKUP",
        },
    ],
}

SEED_SCENARIOS: list[dict[str, Any]] = [
    {
        "title": "Annual salary review",
        "kind": "JOB_TERMS",
        "counterpart": "my manager",
        "context": "Two years in the role, strong reviews, and a competing offer "
        "in hand. The budget cycle closes at the end of the month.",
        "difficulty": "MEDIUM",
        "meeting_at": "2026-12-03T09:00:00Z",
        "items": [
            {
                "name": "Monthly salary",
                "unit": "CURRENCY",
                "direction": "MORE",
                "start_value": 18000,
                "target_value": 21000,
                "walk_away_value": 19000,
            },
            {
                "name": "Vacation days",
                "unit": "DAYS",
                "direction": "MORE",
                "start_value": 12,
                "target_value": 18,
                "walk_away_value": 14,
            },
            {
                "name": "Remote days per week",
                "unit": "COUNT",
                "direction": "MORE",
                "start_value": 1,
                "target_value": 3,
                "walk_away_value": 2,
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
        "counterpart_role": "Private seller",
        "counterpart_traits": ["Patient", "Knows the market"],
        "items": [
            {
                "name": "Price",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 62000,
                "target_value": 54000,
                "walk_away_value": 58000,
            },
            {
                "name": "Warranty months",
                "unit": "COUNT",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 6,
                "walk_away_value": 3,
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
                "walk_away_value": 270,
            },
            {
                "name": "Payment terms",
                "unit": "DAYS",
                "direction": "LESS",
                "start_value": 60,
                "target_value": 30,
                "walk_away_value": 55,
            },
            {
                "name": "Upfront deposit",
                "unit": "PERCENT",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 30,
                "walk_away_value": 10,
            },
        ],
    },
]


def seed_scenarios(engine: Engine) -> int:
    """Add the example scenarios on first start only. Returns how many were added.

    First start means: the database has no scenarios at all and has never had
    its examples (no "examples_added" marker). The marker is written either
    way, so an example the user deleted or renamed stays that way across
    restarts, even if they delete every scenario. A database that already has
    scenarios gets the marker and no examples. Each example is stored with
    is_example = True. One random.Random(42) draws the limits,
    one derived Random per example in a fixed order, so every machine gets the
    same examples with the same hidden limits.
    """
    rng = random.Random(SEED_RANDOM_SEED)
    with Session(engine) as db:
        if db.get(AppMeta, EXAMPLES_ADDED) is not None:
            return 0
        db.add(AppMeta(key=EXAMPLES_ADDED, value=utc_now().isoformat()))
        if db.exec(select(Scenario.id).limit(1)).first() is not None:
            db.commit()  # an existing database: remember, but add nothing
            return 0
        for row in SEED_SCENARIOS:
            payload = ScenarioCreate.model_validate(row)
            row_rng = random.Random(rng.getrandbits(64))
            scenario = insert_scenario(db, payload, row_rng, is_example=True)
            for argument in SEED_ARGUMENTS.get(payload.title, []):
                add_argument(db, scenario.id, ArgumentCreate.model_validate(argument))
            db.commit()
        return len(SEED_SCENARIOS)
