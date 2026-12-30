"""E2E-only Gemini 503 injection; local Gemma requests still run normally."""

import uvicorn
from app import main
from app.reply_agent import reply_agent
from pydantic_ai import ModelHTTPError
from pydantic_ai.models.function import FunctionModel


def unavailable(messages, info):
    raise ModelHTTPError(503, "google:gemini-3.5-flash-lite")


failed_google = FunctionModel(unavailable)


@main.app.middleware("http")
async def overload(request, call_next):
    # Request-local overrides apply to the primary agents only. The existing
    # fallback constructs separate Gemma agents with their real validators.
    with (
        reply_agent.override(model=failed_google),
        main.assess_agent.override(model=failed_google),
        main.feedback_agent.override(model=failed_google),
    ):
        return await call_next(request)


if __name__ == "__main__":
    uvicorn.run(main.app, host="0.0.0.0", port=8001)
