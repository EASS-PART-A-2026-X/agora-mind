"""Request-local model selection and a short pause after Google's quota errors.

No environment mutation: concurrent requests keep their own model and validators.
The pause is process-local, like the daily budget, and never stores user content.
"""

import asyncio
import logging
import os
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

from fastapi import HTTPException
from pydantic_ai import Agent, ModelHTTPError
from pydantic_ai.usage import RunUsage, UsageLimits

_selected: ContextVar[str | None] = ContextVar("agora_selected_model", default=None)


def configured_model() -> str:
    name = os.getenv("AI_MODEL", "").strip()
    return "" if name == "offline" else name


def active_model() -> str:
    selected = _selected.get()
    return configured_model() if selected is None else selected


def fallback_model() -> str:
    """Opt-in, local Gemma only; never silently choose another paid provider."""
    name = os.getenv("AI_FALLBACK_MODEL", "").strip()
    if (
        configured_model().startswith("google:")
        and name.startswith("ollama:")
        and "gemma" in name.lower()
        and not name.endswith("-cloud")
    ):
        return name
    return ""


def using_fallback() -> bool:
    return _selected.get() is not None


@contextmanager
def select_fallback():
    token = _selected.set(fallback_model())
    try:
        yield
    finally:
        _selected.reset(token)


class QuotaExceeded(HTTPException):
    def __init__(self) -> None:
        super().__init__(429, "AI budget exceeded")


class QuotaPause:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._until = 0.0

    def active(self) -> bool:
        with self._lock:
            return monotonic() < self._until

    def start(self) -> None:
        # A 429 can be RPM, TPM or RPD. Do not guess which, or permanently
        # disable Google on a short burst. Operators can increase the pause.
        seconds = int(os.getenv("AI_QUOTA_COOLDOWN_SECONDS", "60"))
        with self._lock:
            self._until = monotonic() + max(1, seconds)


quota_pause = QuotaPause()


async def run_model(
    endpoint: str,
    agent: Agent,
    prompt: str,
    deps: object,
    limits: UsageLimits,
    history=None,
):
    """One short retry for Google 503s, inside the caller's single deadline.

    Share usage across attempts. Pydantic AI counts successful responses but
    not HTTP failures, so count the rejected request before another attempt.
    Quota and authentication errors are returned immediately to the caller.
    """
    usage = RunUsage()
    for attempt in range(2):
        try:
            return await agent.run(
                prompt,
                message_history=history,
                deps=deps,
                usage_limits=limits,
                usage=usage,
            )
        except ModelHTTPError as exc:
            usage.requests += 1
            if (
                attempt
                or exc.status_code != 503
                or not active_model().startswith("google:")
            ):
                raise
            logging.getLogger("ai-service").warning(
                "%s provider busy; retrying Google once", endpoint
            )
            await asyncio.sleep(0.25)
