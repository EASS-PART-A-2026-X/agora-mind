import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlmodel import SQLModel

from app.ai_client import ai_service_url
from app.analytics import Analytics
from app.db import get_database_url, make_engine, migrate_removed_terms, upgrade_schema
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

_AI_STATUS_TTL_SECONDS = 2.0
_ai_status_at = 0.0
_ai_status_value: dict[str, object] = {
    "available": False,
    "model": None,
    "reason": "not_configured",
}


def ai_service_status() -> dict[str, object]:
    """Whether live negotiation is available, cached for 2 s.

    Not configured (no AI_SERVICE_URL): available False, reason
    "not_configured". Configured: the AI service's own /health is asked; it
    is available only when it answers 200 and reports a model configured.
    Anything else is "unreachable" or "model_not_configured". The frontend
    reads this from /health to say so in words and disable live practice
    (rounds, forks, feedback, starting a try) while reads stay open.
    trust_env=False: the check never goes through a proxy, whatever the
    machine's proxy variables hold.
    """
    global _ai_status_at, _ai_status_value
    now = time.monotonic()
    if now - _ai_status_at < _AI_STATUS_TTL_SECONDS:
        return _ai_status_value
    url = ai_service_url()
    if not url:
        value: dict[str, object] = {
            "available": False,
            "model": None,
            "reason": "not_configured",
        }
    else:
        try:
            with httpx.Client(
                timeout=httpx.Timeout(2.0, connect=1.0), trust_env=False
            ) as client:
                response = client.get(f"{url.rstrip('/')}/health")
            body = response.json() if response.status_code == 200 else {}
            configured = bool(body.get("model_configured", bool(body.get("model"))))
            value = {
                "available": configured,
                "model": body.get("model"),
                "reason": (
                    "local_fallback"
                    if configured and body.get("degraded") is True
                    else "ok"
                    if configured
                    else "model_not_configured"
                ),
            }
        except Exception:  # noqa: BLE001 - any failure means unavailable
            value = {"available": False, "model": None, "reason": "unreachable"}
    _ai_status_at = now
    _ai_status_value = value
    return value


def create_app(database_url: str | None = None) -> FastAPI:
    """Build the app. The DB engine is created on startup, not at import time."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(database_url or get_database_url())
        SQLModel.metadata.create_all(engine)
        upgrade_schema(engine)
        migrate_removed_terms(engine)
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
    def health() -> dict[str, object]:
        return {"status": "ok", "ai_service": ai_service_status()}

    return app


app = create_app()
