"""Run behind Caddy only. Never accept a principal supplied by a browser."""

import factors
from fastapi import Request
from guard import app

app.include_router(factors.router)


@app.middleware("http")
async def authorize(request: Request, call_next):
    response = await call_next(request)
    if request.url.path == "/accepted" and response.status_code == 204:
        response.headers["X-Agora-Access"] = (
            "pass" if factors.allowed(request) else "verify"
        )
    return response
