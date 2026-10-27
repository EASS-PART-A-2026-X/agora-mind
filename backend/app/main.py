from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlmodel import SQLModel

from app.db import get_database_url, make_engine
from app.routers import dilemmas, sessions
from app.seed import seed_dilemmas


def create_app(database_url: str | None = None) -> FastAPI:
    """Build the app. The DB engine is created on startup, not at import time."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(database_url or get_database_url())
        SQLModel.metadata.create_all(engine)
        seed_dilemmas(engine)
        app.state.engine = engine
        yield
        engine.dispose()

    app = FastAPI(title="socratic-mind backend", version="0.1.0", lifespan=lifespan)
    app.include_router(dilemmas.router)
    app.include_router(sessions.router)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
