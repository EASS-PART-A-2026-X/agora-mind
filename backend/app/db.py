import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine, event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from app.models import format_value

DEFAULT_DATABASE_URL = "sqlite:///data/app.db"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def make_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    kwargs: dict = {}
    if url.get_backend_name() == "sqlite":
        # FastAPI runs sync endpoints in a threadpool, so connections cross threads.
        kwargs["connect_args"] = {"check_same_thread": False}
        if url.database in (None, "", ":memory:"):
            # One shared connection: each new connection would get its own empty DB.
            kwargs["poolclass"] = StaticPool
        else:
            Path(url.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(database_url, **kwargs)
    if url.get_backend_name() == "sqlite":
        # SQLite ignores foreign keys unless each connection turns them on.
        @event.listens_for(engine, "connect")
        def sqlite_pragmas(dbapi_connection, _record) -> None:
            dbapi_connection.execute("PRAGMA foreign_keys=ON")
            # WAL lets a read proceed while a write holds the database, and
            # busy_timeout makes a short lock wait instead of an instant error.
            dbapi_connection.execute("PRAGMA journal_mode=WAL")
            dbapi_connection.execute("PRAGMA busy_timeout=5000")

    return engine


# Columns added after the first release. create_all() makes new tables but never
# adds a column to an existing one, so an older database gets them here.
# (table, column, SQL type and default, statement that fills existing rows)
ADDED_COLUMNS: list[tuple[str, str, str, str | None]] = [
    (
        "scenario_items",
        "walk_away_value",
        "FLOAT NOT NULL DEFAULT 0",
        # The floor of an older item is its start value: any deal it allowed
        # before still counts as at or above the floor.
        "UPDATE scenario_items SET walk_away_value = start_value",
    ),
    ("scenarios", "meeting_at", "DATETIME", None),
    ("scenarios", "counterpart_role", "VARCHAR(80) NOT NULL DEFAULT ''", None),
    ("scenarios", "counterpart_traits", "JSON NOT NULL DEFAULT '[]'", None),
    ("scenarios", "kind_label", "VARCHAR(30) NOT NULL DEFAULT ''", None),
    ("scenario_items", "unit_label", "VARCHAR(20) NOT NULL DEFAULT ''", None),
    (
        "scenarios",
        "is_example",
        "BOOLEAN NOT NULL DEFAULT 0",
        # Before this column, the seeds were the only examples and were kept
        # by title, so this one-time upgrade marks them by title. From now on
        # the flag is set only when examples are added to an empty database.
        "UPDATE scenarios SET is_example = 1 WHERE title IN "
        "('Annual salary review', 'Buying a used car', 'Website redesign quote', "
        "'Rent renewal', 'Tutoring hourly rate', 'Buying a phone plan', "
        "'Selling my old laptop', 'Car insurance renewal', 'New job offer', "
        "'Gym membership')",
    ),
    # Rounds saved before the AI service existed were all scripted.
    ("rounds", "reply_source", "VARCHAR(8) NOT NULL DEFAULT 'scripted'", None),
    # Rounds saved before earned concessions followed the old schedule: every
    # round from 2 on climbed one step, as an "unavailable" round does now.
    # Round 1 is never assessed. They were never rated and never moved.
    (
        "rounds",
        "assessment",
        "VARCHAR(11) NOT NULL DEFAULT 'unavailable'",
        "UPDATE rounds SET assessment = 'none' WHERE number = 1",
    ),
    ("rounds", "argument_strength", "VARCHAR(6)", None),
    ("rounds", "argument_moved", "BOOLEAN NOT NULL DEFAULT 0", None),
    ("rounds", "concession_steps", "INTEGER", None),
]


def upgrade_schema(engine: Engine) -> list[str]:
    """Add missing columns to an older database. Returns "table.column" added."""
    added: list[str] = []
    with engine.begin() as conn:
        inspector = inspect(conn)
        tables = set(inspector.get_table_names())
        for table, column, sql_type, fill in ADDED_COLUMNS:
            if table not in tables:
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            if column in existing:
                continue
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))
            if fill:
                conn.execute(text(fill))
            added.append(f"{table}.{column}")
    return added


# Round 4: the "Warranty months" term was a seed default for the used-car
# example until round 2 removed it from the seed — but an existing database
# keeps the old item, its offers and the messages that quoted it, which is
# what Roni's screenshots showed. This migration strips it from saved data:
# the item itself, its round offers and agreed values, the clause in stored
# round messages, the saved set-up draft, and saved labels. It runs once,
# guarded by the app_meta marker, on every start after upgrade_schema.
REMOVED_TERM = "warranty months"
WARRANTY_REMOVED_KEY = "warranty_removed_v1"
# ", Warranty months 0" / "Warranty months of 6, " — the two shapes the
# app-generated messages used ("My offer is Price 62,000, Warranty months
# 0." / "Could we agree on Price of 54,000, Warranty months of 6?").
_TERM_CLAUSE = re.compile(
    r",\s*warranty months (?:of\s+)?[\d,]+(?:\.\d+)?"
    r"|warranty months (?:of\s+)?[\d,]+(?:\.\d+)?,\s*",
    re.IGNORECASE,
)
_BROKEN_OFFER = re.compile(r"(?i)my offer is\s*[.!]?\s*$")


def _scrub_term_clause(text: str) -> str:
    scrubbed = _TERM_CLAUSE.sub("", text)
    scrubbed = re.sub(r"\s{2,}", " ", scrubbed)
    scrubbed = scrubbed.replace(" .", ".").replace(" ,", ",").strip()
    return scrubbed


def migrate_removed_terms(engine: Engine) -> dict[str, int]:
    """Strip the removed "Warranty months" term from an older database.

    Returns what changed, per table. Idempotent: a second run finds the
    marker and does nothing. The user's own words are left alone — an
    argument the user typed stays as typed; only the app-generated term,
    its stored values and the messages that quoted it are removed. A
    feedback review that still mentions the term after scrubbing is
    deleted (it is regenerable from "Get feedback") so the word appears
    nowhere in stored data.
    """
    counts = {
        "items": 0,
        "round_offers": 0,
        "agreed_values": 0,
        "rounds": 0,
        "drafts": 0,
        "labels": 0,
        "feedback": 0,
    }
    with engine.begin() as conn:
        if conn.execute(
            text(
                "SELECT value FROM app_meta WHERE key = :key",
            ),
            {"key": WARRANTY_REMOVED_KEY},
        ).first():
            return counts

        item_ids = [
            row[0]
            for row in conn.execute(
                text(
                    "SELECT id FROM scenario_items WHERE lower(name) = :name",
                ),
                {"name": REMOVED_TERM},
            )
        ]
        if item_ids:
            ids = ", ".join(str(i) for i in item_ids)
            counts["round_offers"] = conn.execute(
                text(f"DELETE FROM round_offers WHERE item_id IN ({ids})")
            ).rowcount
            counts["agreed_values"] = conn.execute(
                text(f"DELETE FROM agreed_values WHERE item_id IN ({ids})")
            ).rowcount
            counts["items"] = conn.execute(
                text(f"DELETE FROM scenario_items WHERE id IN ({ids})")
            ).rowcount

        # Stored round messages quoted the term ("My offer is Price 62,000,
        # Warranty months 0."). Scrub the clause; a counterpart message left
        # as "My offer is." is rebuilt from the round's remaining offers.
        for row in conn.execute(
            text("SELECT id, user_message, counterpart_message FROM rounds")
        ):
            rid, user_message, counterpart = row
            new_user = _scrub_term_clause(user_message)
            new_counterpart = (
                _scrub_term_clause(counterpart) if counterpart else counterpart
            )
            if new_counterpart and _BROKEN_OFFER.search(new_counterpart):
                offers = conn.execute(
                    text(
                        "SELECT si.name, si.unit, si.unit_label, ro.value"
                        " FROM round_offers ro"
                        " JOIN scenario_items si ON si.id = ro.item_id"
                        " WHERE ro.round_id = :rid"
                        " ORDER BY si.position",
                    ),
                    {"rid": rid},
                ).all()
                if offers:
                    new_counterpart = (
                        "My offer is "
                        + ", ".join(
                            f"{name} {format_value(value, unit, label)}"
                            for name, unit, label, value in offers
                        )
                        + "."
                    )
            if new_user != user_message or new_counterpart != counterpart:
                conn.execute(
                    text(
                        "UPDATE rounds SET user_message = :user,"
                        " counterpart_message = :counterpart WHERE id = :rid",
                    ),
                    {
                        "user": new_user,
                        "counterpart": new_counterpart,
                        "rid": rid,
                    },
                )
                counts["rounds"] += 1

        # A saved set-up draft may hold the term as one of its items.
        for row in conn.execute(text("SELECT id, state FROM setup_drafts")):
            draft_id, state_json = row
            state = json.loads(state_json)
            answers = state.get("answers", {})
            items = answers.get("items", [])
            kept = [
                item
                for item in items
                if str(item.get("name", "")).casefold() != REMOVED_TERM
            ]
            if len(kept) != len(items):
                if not kept:
                    conn.execute(
                        text("DELETE FROM setup_drafts WHERE id = :id"),
                        {"id": draft_id},
                    )
                else:
                    answers["items"] = kept
                    conn.execute(
                        text("UPDATE setup_drafts SET state = :state WHERE id = :id"),
                        {"state": json.dumps(state), "id": draft_id},
                    )
                counts["drafts"] += 1

        counts["labels"] = conn.execute(
            text("DELETE FROM saved_labels WHERE lower(text) = :name"),
            {"name": REMOVED_TERM},
        ).rowcount

        # Feedback is the coach's review, not the user's words: scrub the
        # clause, and drop a review that still mentions the term — it can
        # be regenerated from "Get feedback".
        for row in conn.execute(text("SELECT id, review FROM attempt_feedback")):
            feedback_id, review_json = row
            review = json.loads(review_json)

            def scrub(value: object) -> object:
                if isinstance(value, str):
                    return _scrub_term_clause(value)
                if isinstance(value, list):
                    return [scrub(v) for v in value]
                if isinstance(value, dict):
                    return {k: scrub(v) for k, v in value.items()}
                return value

            scrubbed = scrub(review)
            if json.dumps(scrubbed).casefold().find("warranty") >= 0:
                conn.execute(
                    text("DELETE FROM attempt_feedback WHERE id = :id"),
                    {"id": feedback_id},
                )
                counts["feedback"] += 1
            elif scrubbed != review:
                conn.execute(
                    text(
                        "UPDATE attempt_feedback SET review = :review WHERE id = :id",
                    ),
                    {"review": json.dumps(scrubbed), "id": feedback_id},
                )

        conn.execute(
            text("INSERT INTO app_meta (key, value) VALUES (:key, :value)"),
            {"key": WARRANTY_REMOVED_KEY, "value": "1"},
        )
    return counts


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


DbSession = Annotated[Session, Depends(get_session)]
