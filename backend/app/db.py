import os
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine, event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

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
        def enable_foreign_keys(dbapi_connection, _record) -> None:
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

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
        "('Annual salary review', 'Buying a used car', 'Website redesign quote')",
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


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


DbSession = Annotated[Session, Depends(get_session)]
