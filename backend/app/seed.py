import random
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, select

from app.models import AppMeta, ArgumentCreate, Scenario, ScenarioCreate, utc_now
from app.routers.arguments import add_argument
from app.routers.scenarios import insert_scenario

SEED_RANDOM_SEED = 42
EXAMPLES_ADDED = "examples_added"  # the AppMeta key set on first start
# The AppMeta key set once the newer examples (everything after the original
# three) have been backfilled into an older database. Fresh databases get all
# ten at once and both keys are written then.
NEW_EXAMPLES_ADDED = "examples_added_v2"
# The three examples the app shipped with first. A database that already had
# them never gets them back if the user deleted or renamed one — the backfill
# below only ever adds titles outside this set.
ORIGINAL_SEED_TITLES = frozenset(
    {"Annual salary review", "Buying a used car", "Website redesign quote"}
)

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
    "Rent renewal": [
        {"text": "Similar flats in the building rent for 3,900.", "priority": "LEAD"},
        {"text": "I have always paid on time.", "priority": "BACKUP"},
        {"text": "I can sign for two years.", "priority": "BACKUP"},
    ],
    "Tutoring hourly rate": [
        {"text": "Other tutors in the area charge 110 an hour.", "priority": "LEAD"},
        {"text": "I will pay for a month in advance.", "priority": "BACKUP"},
        {"text": "My friend also wants lessons.", "priority": "BACKUP"},
    ],
    "Buying a phone plan": [
        {
            "text": "A rival provider offers the same plan for 85 a month.",
            "priority": "LEAD",
        },
        {"text": "I have been a customer for three years.", "priority": "BACKUP"},
    ],
    "Selling my old laptop": [
        {"text": "It has a new battery and an upgraded SSD.", "priority": "LEAD"},
        {"text": "The same model sells for 1,900 online.", "priority": "BACKUP"},
        {"text": "I can deliver it today.", "priority": "BACKUP"},
    ],
    "Car insurance renewal": [
        {"text": "I have had no claims in five years.", "priority": "LEAD"},
        {"text": "A rival insurer quoted me 4,300.", "priority": "BACKUP"},
    ],
    "New job offer": [
        {"text": "I have another offer at 24,000 a month.", "priority": "LEAD"},
        {
            "text": "I bring five years of experience in their stack.",
            "priority": "BACKUP",
        },
        {"text": "I can start within two weeks.", "priority": "BACKUP"},
    ],
    "Gym membership": [
        {"text": "The gym across the street charges 190 a month.", "priority": "LEAD"},
        {"text": "Two friends will join with me.", "priority": "BACKUP"},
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
    {
        "title": "Rent renewal",
        "kind": "PURCHASE",
        "counterpart": "my landlord",
        "context": "The lease ends next month and the landlord wants a higher "
        "rent. Similar flats in the building go for less.",
        "difficulty": "MEDIUM",
        "items": [
            {
                "name": "Monthly rent",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 4500,
                "target_value": 3800,
                "walk_away_value": 4200,
            },
            {
                "name": "Notice period",
                "unit": "DAYS",
                "direction": "LESS",
                "start_value": 90,
                "target_value": 30,
                "walk_away_value": 60,
            },
        ],
    },
    {
        "title": "Tutoring hourly rate",
        "kind": "PURCHASE",
        "counterpart": "my private tutor",
        "context": "You take a private lesson every week and the hourly price "
        "went up. Other tutors in the area charge less.",
        "difficulty": "EASY",
        "items": [
            {
                "name": "Hourly rate",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 150,
                "target_value": 100,
                "walk_away_value": 120,
            },
            {
                "name": "Lessons per month",
                "unit": "COUNT",
                "direction": "MORE",
                "start_value": 4,
                "target_value": 8,
                "walk_away_value": 6,
            },
        ],
    },
    {
        "title": "Buying a phone plan",
        "kind": "PURCHASE",
        "counterpart": "my provider",
        "context": "Your contract is up and the provider wants you to renew "
        "at the same price. A rival offers more data for less.",
        "difficulty": "EASY",
        "items": [
            {
                "name": "Monthly price",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 120,
                "target_value": 80,
                "walk_away_value": 100,
            },
            {
                "name": "Data",
                "unit": "CUSTOM",
                "unit_label": "GB",
                "direction": "MORE",
                "start_value": 50,
                "target_value": 200,
                "walk_away_value": 100,
            },
        ],
    },
    {
        "title": "Selling my old laptop",
        "kind": "PURCHASE",
        "counterpart": "the buyer",
        "context": "A buyer found your listing for a two-year-old laptop with "
        "a new battery. The same model sells for more online.",
        "difficulty": "MEDIUM",
        "items": [
            {
                "name": "Price",
                "unit": "CURRENCY",
                "direction": "MORE",
                "start_value": 1200,
                "target_value": 1800,
                "walk_away_value": 1400,
            },
            {
                "name": "Discount for quick payment",
                "unit": "PERCENT",
                "direction": "LESS",
                "start_value": 10,
                "target_value": 0,
                "walk_away_value": 5,
            },
        ],
    },
    {
        "title": "Car insurance renewal",
        "kind": "PURCHASE",
        "counterpart": "my insurer",
        "context": "The yearly premium went up even though you have had no "
        "claims in five years. A rival quoted you less.",
        "difficulty": "MEDIUM",
        "items": [
            {
                "name": "Yearly premium",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 5200,
                "target_value": 4200,
                "walk_away_value": 4800,
            },
            {
                "name": "Deductible",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 2000,
                "target_value": 1000,
                "walk_away_value": 1500,
            },
        ],
    },
    {
        "title": "New job offer",
        "kind": "JOB_TERMS",
        "counterpart": "the hiring manager",
        "context": "You have an offer from a company you like, below what "
        "another company offered you. They want an answer this week.",
        "difficulty": "HARD",
        "items": [
            {
                "name": "Monthly salary",
                "unit": "CURRENCY",
                "direction": "MORE",
                "start_value": 20000,
                "target_value": 26000,
                "walk_away_value": 22000,
            },
            {
                "name": "Signing bonus",
                "unit": "CURRENCY",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 10000,
                "walk_away_value": 5000,
            },
            {
                "name": "Remote days per week",
                "unit": "COUNT",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 2,
                "walk_away_value": 1,
            },
        ],
    },
    {
        "title": "Gym membership",
        "kind": "PURCHASE",
        "counterpart": "the gym manager",
        "context": "The gym raised its monthly fee. The gym across the street "
        "is cheaper, and two friends would join with you.",
        "difficulty": "EASY",
        "items": [
            {
                "name": "Monthly fee",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 250,
                "target_value": 180,
                "walk_away_value": 210,
            },
            {
                "name": "Free guest passes per month",
                "unit": "COUNT",
                "direction": "MORE",
                "start_value": 0,
                "target_value": 4,
                "walk_away_value": 2,
            },
        ],
    },
]


def _row_randoms() -> dict[str, random.Random]:
    """One derived Random per seed, in SEED_SCENARIOS order.

    Replayed from the start every time, so a backfilled example gets the
    same hidden limits as on a fresh install — the original three keep the
    draws they always had, and the newer ones the draws after them.
    """
    rng = random.Random(SEED_RANDOM_SEED)
    return {row["title"]: random.Random(rng.getrandbits(64)) for row in SEED_SCENARIOS}


def _add_example(db: Session, row: dict[str, Any], row_rng: random.Random) -> None:
    payload = ScenarioCreate.model_validate(row)
    scenario = insert_scenario(db, payload, row_rng, is_example=True)
    for argument in SEED_ARGUMENTS.get(payload.title, []):
        add_argument(db, scenario.id, ArgumentCreate.model_validate(argument))
    db.commit()


def seed_scenarios(engine: Engine) -> int:
    """Add the example scenarios. Returns how many were added.

    First start (no "examples_added" marker): all ten examples are added
    when the database has no scenarios at all. The marker is written either
    way, so an example the user deleted or renamed stays that way across
    restarts, even if they delete every scenario. A database that already
    has scenarios gets the marker and no examples.

    Older database (the marker is there, but no "examples_added_v2" marker):
    the seven newer examples are backfilled — only titles outside
    ORIGINAL_SEED_TITLES, and only when no scenario with that title exists
    yet, so a newer example the user already deleted stays deleted. The
    backfill runs once: the v2 marker is written either way. Each example
    is stored with is_example = True.
    """
    row_randoms = _row_randoms()
    with Session(engine) as db:
        if db.get(AppMeta, EXAMPLES_ADDED) is None:
            db.add(AppMeta(key=EXAMPLES_ADDED, value=utc_now().isoformat()))
            db.add(AppMeta(key=NEW_EXAMPLES_ADDED, value=utc_now().isoformat()))
            if db.exec(select(Scenario.id).limit(1)).first() is not None:
                db.commit()  # an existing database: remember, but add nothing
                return 0
            for row in SEED_SCENARIOS:
                _add_example(db, row, row_randoms[row["title"]])
            return len(SEED_SCENARIOS)
        if db.get(AppMeta, NEW_EXAMPLES_ADDED) is not None:
            return 0
        db.add(AppMeta(key=NEW_EXAMPLES_ADDED, value=utc_now().isoformat()))
        existing = {row.title for row in db.exec(select(Scenario.title)).all()}
        added = 0
        for row in SEED_SCENARIOS:
            if row["title"] in ORIGINAL_SEED_TITLES:
                continue  # a deleted or renamed original stays that way
            if row["title"] in existing:
                continue
            _add_example(db, row, row_randoms[row["title"]])
            added += 1
        db.commit()
        return added
