from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlmodel import SQLModel

from app.analytics import Analytics
from app.db import get_database_url, make_engine, upgrade_schema
from app.routers import (
    arguments,
    attempts,
    draft,
    feedback,
    items,
    labels,
    profile,
    scenarios,
    summary,
)
from app.routers.profile import move_legacy_avatar
from app.seed import seed_scenarios


def create_app(database_url: str | None = None) -> FastAPI:
    """Build the app. The DB engine is created on startup, not at import time."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(database_url or get_database_url())
        SQLModel.metadata.create_all(engine)
        upgrade_schema(engine)
        move_legacy_avatar(engine)
        seed_scenarios(engine)
        app.state.engine = engine
        app.state.analytics = Analytics.from_env()  # off without POSTHOG_API_KEY
        yield
        app.state.analytics.shutdown()  # send what is still queued
        engine.dispose()

    app = FastAPI(title="Agora Mind API", version="0.1.0", lifespan=lifespan)
    app.include_router(scenarios.router)
    app.include_router(attempts.router)
    app.include_router(arguments.router)
    app.include_router(summary.router)
    app.include_router(items.router)
    app.include_router(labels.router)
    app.include_router(profile.router)
    app.include_router(draft.router)
    app.include_router(feedback.router)

    @app.exception_handler(RequestValidationError)
    async def validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Only loc, msg and type. FastAPI's default also echoes `input`, which
        # crashes JSON encoding for NaN/Infinity (500 instead of 422) and would
        # repeat whatever the client sent.
        detail = [
            {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
            for e in exc.errors()
        ]
        return JSONResponse(
            {"detail": detail}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
        )

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
