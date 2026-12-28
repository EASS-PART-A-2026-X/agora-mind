"""Public HTTP boundary for the unchanged backend. No model credentials here."""

import os
import re
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware

ROUTES = {
    "GET": r"/(health|scenarios|scenarios/\d+(/(summary|arguments))?|attempts|attempts/\d+(/(outcome|feedback))?|labels|profile|profile/images|profile/images/\d+|draft)",
    "POST": r"/(scenarios|scenarios/\d+/(copy|arguments|attempts)|attempts/\d+/(rounds|fork|close|feedback)|items/check|labels|profile/images)",
    "PATCH": r"/(scenarios/\d+|arguments/\d+|profile)",
    "PUT": r"/draft",
    "DELETE": r"/(scenarios/\d+|arguments/\d+|attempts/\d+|labels/\d+|profile/images/\d+|draft)",
}


def create_app(backend_url=None, origins=None, static_dir=None, transport=None):
    backend_url = backend_url or os.getenv("WEB_BACKEND_URL", "http://127.0.0.1:8000")
    origins = (
        origins
        if origins is not None
        else [
            o.strip()
            for o in os.getenv("WEB_ALLOWED_ORIGINS", "").split(",")
            if o.strip()
        ]
    )
    if not origins or any(
        not re.fullmatch(r"https?://[a-zA-Z0-9.:-]+", o) for o in origins
    ):
        raise ValueError("Set WEB_ALLOWED_ORIGINS to exact frontend origins")
    static = Path(static_dir or os.getenv("WEB_STATIC_DIR", "/app/web"))
    writes = deque()
    ai_running = 0

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(
            base_url=backend_url,
            timeout=httpx.Timeout(150, connect=2),
            trust_env=False,
            follow_redirects=False,
            transport=transport,
        ) as client:
            app.state.client = client
            yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=list(ROUTES),
        allow_headers=["Content-Type", "X-Analytics-Id"],
    )

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'"
        )
        if not request.url.path.startswith("/api") and static.is_dir():
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data:; media-src 'self'; font-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
            )
        return response

    @app.get("/healthz")
    async def health():
        return {"status": "ok"}

    @app.api_route("/api/{path:path}", methods=list(ROUTES))
    async def proxy(path: str, request: Request):
        nonlocal ai_running
        route = "/" + path
        if not re.fullmatch(ROUTES[request.method], route):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        write = request.method != "GET"
        # Public shared demo, no accounts. Reject cross-site browser writes.
        # No cookies or credentials are forwarded to the private backend.
        if write and request.headers.get("origin") not in origins:
            return JSONResponse(
                {"detail": "Open the app from its configured website."}, status_code=403
            )
        now = time.monotonic()
        while writes and writes[0] < now - 60:
            writes.popleft()
        if write and len(writes) >= 60:
            return JSONResponse(
                {"detail": "Too many changes. Wait a minute and try again."},
                status_code=429,
            )
        if write:
            writes.append(now)
        is_ai = request.method == "POST" and bool(
            re.search(r"/(rounds|fork|feedback)$", route)
        )
        chunks = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > 400_000:
                return JSONResponse(
                    {"detail": "That request is too large."}, status_code=413
                )
            chunks.append(chunk)
        forwarded = {
            k: v
            for k, v in request.headers.items()
            if k.lower() in {"content-type", "x-analytics-id"}
        }
        if is_ai and ai_running >= 2:
            return JSONResponse(
                {"detail": "Practice is busy. Try again in a minute."}, status_code=429
            )
        if is_ai:
            ai_running += 1
        try:
            response = await request.app.state.client.request(
                request.method,
                route,
                params=request.query_params,
                content=b"".join(chunks),
                headers=forwarded,
            )
            return Response(
                response.content,
                status_code=response.status_code,
                media_type=response.headers.get("content-type", "application/json"),
            )
        except (TimeoutError, httpx.HTTPError):
            # A failed upstream response can follow a committed write. Never claim
            # it wasn't saved, and never retry a mutation at this boundary.
            return JSONResponse(
                {
                    "detail": "Your change may have been saved. Reload the page to check before trying again."
                    if write
                    else "The server is waking up or unavailable. Wait, then reload."
                },
                status_code=504,
            )
        finally:
            if is_ai:
                ai_running -= 1

    if static.is_dir():
        app.mount("/static", StaticFiles(directory=static / "static"), name="static")
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}")
        async def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "Not found"}, status_code=404)
            return FileResponse(static / "index.html")

    return app
