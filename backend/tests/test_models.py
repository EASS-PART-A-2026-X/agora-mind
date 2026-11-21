from collections.abc import Iterator
from datetime import datetime

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel

from app.db import make_engine
from app.models import (
    AgreedValue,
    Attempt,
    AttemptPublic,
    AttemptStatus,
    Difficulty,
    Direction,
    ItemCreate,
    ItemPublic,
    OutcomePublic,
    Round,
    RoundOffer,
    RoundPublic,
    Scenario,
    ScenarioCreate,
    ScenarioItem,
    ScenarioKind,
    ScenarioPublic,
    ScenarioUpdate,
    Unit,
)


def item(**overrides) -> dict:
    body = {
        "name": "Salary",
        "unit": "CURRENCY",
        "direction": "MORE",
        "start_value": 20000,
        "target_value": 24000,
    }
    body |= overrides
    # The floor defaults to the item's own start value, which is always valid,
    # so tests about other fields don't have to think about it.
    body.setdefault("walk_away_value", body["start_value"])
    return body


def scenario(**overrides) -> dict:
    body = {
        "title": "Raise talk",
        "kind": "JOB_TERMS",
        "counterpart": "my manager",
        "items": [item()],
    }
    return body | overrides


# --- ItemCreate: target vs start ---


@pytest.mark.parametrize(
    ("direction", "start", "target"),
    [("MORE", 100, 101), ("MORE", 0, 0.5), ("LESS", 101, 100), ("LESS", 0.5, 0)],
)
def test_item_target_strictly_better_is_accepted(direction, start, target) -> None:
    parsed = ItemCreate(
        **item(direction=direction, start_value=start, target_value=target)
    )
    assert parsed.direction is Direction(direction)
    assert parsed.target_value == target


@pytest.mark.parametrize(
    ("direction", "start", "target"),
    [
        ("MORE", 100, 100),
        ("MORE", 100, 99),
        ("LESS", 100, 100),
        ("LESS", 100, 101),
    ],
)
def test_item_target_equal_or_worse_is_rejected(direction, start, target) -> None:
    with pytest.raises(ValidationError, match=f"since you want {direction.lower()}"):
        ItemCreate(**item(direction=direction, start_value=start, target_value=target))


@pytest.mark.parametrize("field", ["start_value", "target_value"])
@pytest.mark.parametrize("bad", [-1, -0.01, float("nan"), float("inf"), "inf"])
def test_item_values_must_be_finite_and_not_negative(field, bad) -> None:
    with pytest.raises(ValidationError):
        ItemCreate(**item(**{field: bad}))


def test_item_strips_name_and_checks_length() -> None:
    assert ItemCreate(**item(name="  Bonus  ")).name == "Bonus"
    assert ItemCreate(**item(name="x" * 60)).name == "x" * 60
    for bad in ["", "   ", "x" * 61]:
        with pytest.raises(ValidationError):
            ItemCreate(**item(name=bad))


@pytest.mark.parametrize(
    "overrides",
    [{"unit": "EUROS"}, {"direction": "UP"}, {"hidden_limit": 5}, {"id": 1}],
)
def test_item_rejects_unknown_values_and_fields(overrides) -> None:
    with pytest.raises(ValidationError):
        ItemCreate(**item(**overrides))


# --- ScenarioCreate ---


def test_scenario_defaults_and_stripping() -> None:
    parsed = ScenarioCreate(**scenario(title="  Raise talk  "))
    assert parsed.title == "Raise talk"
    assert parsed.kind is ScenarioKind.JOB_TERMS
    assert parsed.context == ""
    assert parsed.difficulty is Difficulty.MEDIUM


@pytest.mark.parametrize(
    ("field", "ok", "too_long"),
    [("title", 120, 121), ("counterpart", 80, 81), ("context", 2000, 2001)],
)
def test_scenario_text_lengths(field, ok, too_long) -> None:
    assert len(getattr(ScenarioCreate(**scenario(**{field: "x" * ok})), field)) == ok
    with pytest.raises(ValidationError):
        ScenarioCreate(**scenario(**{field: "x" * too_long}))


@pytest.mark.parametrize("field", ["title", "counterpart"])
def test_scenario_blank_title_or_counterpart_is_rejected(field) -> None:
    with pytest.raises(ValidationError):
        ScenarioCreate(**scenario(**{field: "   "}))


def test_scenario_item_count_is_one_to_six() -> None:
    six = [item(name=f"Item {n}") for n in range(6)]
    assert len(ScenarioCreate(**scenario(items=six)).items) == 6
    for items in ([], [*six, item(name="Item 6")]):
        with pytest.raises(ValidationError):
            ScenarioCreate(**scenario(items=items))


@pytest.mark.parametrize("second", ["Salary", "salary", "  SALARY ", "SaLaRy"])
def test_scenario_item_names_unique_case_insensitive(second) -> None:
    with pytest.raises(ValidationError, match="unique"):
        ScenarioCreate(**scenario(items=[item(), item(name=second)]))


def test_scenario_items_are_validated_individually() -> None:
    bad = item(name="Price", direction="LESS", start_value=10, target_value=12)
    with pytest.raises(ValidationError, match="since you want less"):
        ScenarioCreate(**scenario(items=[item(), bad]))


@pytest.mark.parametrize(
    "overrides",
    [{"kind": "RENT"}, {"difficulty": "IMPOSSIBLE"}, {"id": 1}, {"created_at": "x"}],
)
def test_scenario_rejects_unknown_values_and_fields(overrides) -> None:
    with pytest.raises(ValidationError):
        ScenarioCreate(**scenario(**overrides))


# --- ScenarioUpdate ---


def test_scenario_update_all_optional() -> None:
    assert ScenarioUpdate().model_dump(exclude_unset=True) == {}
    parsed = ScenarioUpdate(difficulty="HARD")
    assert parsed.model_dump(exclude_unset=True) == {"difficulty": Difficulty.HARD}


@pytest.mark.parametrize(
    "field", ["title", "kind", "counterpart", "context", "difficulty", "items"]
)
def test_scenario_update_rejects_null(field) -> None:
    with pytest.raises(ValidationError, match="cannot be null"):
        ScenarioUpdate(**{field: None})


def test_scenario_update_items_replace_list_with_same_rules() -> None:
    parsed = ScenarioUpdate(items=[item(name="Days off", unit="DAYS")])
    assert [i.name for i in parsed.items] == ["Days off"]
    for items in ([], [item(), item(name="SALARY")], [item(target_value=1)]):
        with pytest.raises(ValidationError):
            ScenarioUpdate(items=items)


def test_scenario_update_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ScenarioUpdate(hidden_limit=5)


# --- Public schemas never leak hidden_limit ---


@pytest.mark.parametrize(
    "schema", [ItemPublic, ScenarioPublic, AttemptPublic, RoundPublic]
)
def test_public_schemas_have_no_hidden_limit(schema) -> None:
    assert "hidden_limit" not in schema.model_fields
    assert "hidden_limit" not in str(schema.model_json_schema())


def test_outcome_public_is_the_only_one_with_hidden_limit() -> None:
    assert "hidden_limit" in OutcomePublic.model_fields


def test_round_public_has_the_counterpart_offer() -> None:
    assert "counterpart_offer" in RoundPublic.model_fields


# --- Tables, on in-memory SQLite ---


@pytest.fixture
def db() -> Iterator[Session]:
    engine = make_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _scenario_with_item(db: Session) -> tuple[Scenario, ScenarioItem]:
    sc = Scenario(title="Raise talk", kind=ScenarioKind.JOB_TERMS, counterpart="boss")
    db.add(sc)
    db.commit()
    it = ScenarioItem(
        scenario_id=sc.id,
        position=1,
        name="Salary",
        unit=Unit.CURRENCY,
        direction=Direction.MORE,
        start_value=20000,
        target_value=24000,
        walk_away_value=21000,
        hidden_limit=22870,
    )
    db.add(it)
    db.commit()
    return sc, it


def test_tables_defaults(db: Session) -> None:
    sc, _ = _scenario_with_item(db)
    attempt = Attempt(scenario_id=sc.id)
    db.add(attempt)
    db.commit()
    db.refresh(sc)
    assert sc.context == ""
    assert sc.difficulty is Difficulty.MEDIUM
    assert attempt.status is AttemptStatus.ACTIVE
    assert attempt.parent_attempt_id is None
    assert attempt.closed_at is None


def test_item_public_from_table_row_drops_hidden_limit(db: Session) -> None:
    _, it = _scenario_with_item(db)
    dumped = ItemPublic.model_validate(it).model_dump()
    assert "hidden_limit" not in dumped
    assert dumped["name"] == "Salary"


def test_public_created_at_is_utc_with_z(db: Session) -> None:
    sc, it = _scenario_with_item(db)
    db.expire_all()  # reload from SQLite, which drops the timezone
    sc = db.get(Scenario, sc.id)
    public = ScenarioPublic.model_validate(
        {**sc.model_dump(), "items": [ItemPublic.model_validate(it)]}
    )
    text = public.model_dump(mode="json")["created_at"]
    assert text.endswith("Z")
    assert datetime.fromisoformat(text).utcoffset().total_seconds() == 0


def test_round_number_unique_per_attempt(db: Session) -> None:
    sc, _ = _scenario_with_item(db)
    attempt = Attempt(scenario_id=sc.id)
    db.add(attempt)
    db.commit()
    db.add(Round(attempt_id=attempt.id, number=1, user_message="Hi"))
    db.commit()
    db.add(Round(attempt_id=attempt.id, number=1, user_message="Again"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_round_offer_unique_per_round_and_item(db: Session) -> None:
    sc, it = _scenario_with_item(db)
    attempt = Attempt(scenario_id=sc.id)
    db.add(attempt)
    db.commit()
    r = Round(attempt_id=attempt.id, number=1, user_message="Hi")
    db.add(r)
    db.commit()
    db.add(RoundOffer(round_id=r.id, item_id=it.id, value=20000))
    db.commit()
    db.add(RoundOffer(round_id=r.id, item_id=it.id, value=21000))
    with pytest.raises(IntegrityError):
        db.commit()


@pytest.mark.parametrize("number", [0, 11])
def test_round_number_range_enforced_by_database(db: Session, number) -> None:
    sc, _ = _scenario_with_item(db)
    attempt = Attempt(scenario_id=sc.id)
    db.add(attempt)
    db.commit()
    db.add(Round(attempt_id=attempt.id, number=number, user_message="Hi"))
    with pytest.raises(IntegrityError):
        db.commit()


@pytest.mark.parametrize("position", [0, 7])
def test_item_position_range_enforced_by_database(db: Session, position) -> None:
    sc, _ = _scenario_with_item(db)
    db.add(
        ScenarioItem(
            scenario_id=sc.id,
            position=position,
            name="Bonus",
            unit=Unit.CURRENCY,
            direction=Direction.MORE,
            start_value=0,
            target_value=10,
            walk_away_value=0,
            hidden_limit=5,
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()


def test_foreign_keys_enforced(db: Session) -> None:
    db.add(Attempt(scenario_id=999))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    db.add(AgreedValue(attempt_id=999, item_id=999, value=1))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    db.add(RoundOffer(round_id=999, item_id=999, value=1))
    with pytest.raises(IntegrityError):
        db.commit()


def test_fork_points_to_parent_attempt(db: Session) -> None:
    sc, _ = _scenario_with_item(db)
    parent = Attempt(scenario_id=sc.id)
    db.add(parent)
    db.commit()
    child = Attempt(scenario_id=sc.id, parent_attempt_id=parent.id, forked_at_round=3)
    db.add(child)
    db.commit()
    assert AttemptPublic.model_validate(child).parent_attempt_id == parent.id


# --- PERCENT values are at most 100 ---


@pytest.mark.parametrize(
    ("direction", "start", "target"),
    [("MORE", 0, 100), ("MORE", 99.5, 100), ("LESS", 100, 0), ("LESS", 100, 50)],
)
def test_percent_up_to_100_is_accepted(direction, start, target) -> None:
    parsed = ItemCreate(
        **item(
            unit="PERCENT", direction=direction, start_value=start, target_value=target
        )
    )
    assert max(parsed.start_value, parsed.target_value) == 100


@pytest.mark.parametrize(
    ("direction", "start", "target"),
    [("MORE", 0, 100.5), ("MORE", 50, 150), ("LESS", 100.5, 0), ("LESS", 150, 50)],
)
def test_percent_above_100_is_rejected(direction, start, target) -> None:
    with pytest.raises(ValidationError, match="can't be more than 100%"):
        ItemCreate(
            **item(
                unit="PERCENT",
                direction=direction,
                start_value=start,
                target_value=target,
            )
        )


def test_other_units_may_exceed_100() -> None:
    for unit in ("CURRENCY", "DAYS", "HOURS", "COUNT"):
        ItemCreate(**item(unit=unit, start_value=100, target_value=150))
