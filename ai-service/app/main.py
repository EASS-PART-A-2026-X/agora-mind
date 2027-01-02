"""Agora Mind AI service: the counterpart's words, the argument's strength and
the coach feedback.

Only the backend calls it. It stores nothing. Failures map to the statuses in
CLAUDE.md ("AI service contract"), and `detail` is always a fixed sentence,
never the exception's text.

Online-only: the service needs a real model (AI_MODEL). With none configured
there is no scripted fallback: /reply, /assess and /feedback answer 503
"AI model is not configured", while /health keeps working and reports the
model status, so the backend can tell the user live practice is unavailable.
"""

import asyncio
import logging
import os
import threading
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic_ai import (
    Agent,
    ModelAPIError,
    ModelHTTPError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
    UserError,
)
from pydantic_ai.agent import AgentRunResult
from pydantic_ai.usage import UsageLimits

from app import assess_agent as assess_module
from app import feedback_agent as feedback_module
from app.assess_agent import ASSESS_LIMITS, ASSESS_TIMEOUT_SECONDS, assess_agent
from app.feedback_agent import FEEDBACK_LIMITS, FEEDBACK_TIMEOUT_SECONDS, feedback_agent
from app.local_agents import backup_agents
from app.model_routing import (
    Budget,
    ProviderBusy,
    ProviderUnavailable,
    QuotaExceeded,
    backup_pause,
    busy_fallback_enabled,
    busy_pause,
    chain_enabled,
    configuration_warnings,
    configured_model,
    fallback_models,
    handoff_reason,
    local_fallback_active,
    local_pause,
    quota_pause,
    run_model,
    select_model,
    stage_timeout,
    using_fallback,
    using_local_fallback,
)
from app.reply_agent import (
    OFF_TOPIC,
    REPLY_LIMITS,
    REPLY_TIMEOUT_SECONDS,
    build_model,
    discard_topic_check,
    fallback_reply,
    local_ollama,
    model_configured,
    model_name,
    reply_turn,
    topic_agent,
)
from app.schemas import (
    AssessOutput,
    AssessRequest,
    FeedbackRequest,
    FeedbackResponse,
    ReplyRequest,
    ReplyResponse,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ai-service")
for problem in configuration_warnings():
    logger.warning("fallback chain: %s", problem)


class DailyCap:
    """An in-memory count of agent runs per UTC day (AI_DAILY_REQUEST_LIMIT).

    Unset or empty means no cap. It resets when the service restarts: a guard
    against a runaway bill, not an accounting system.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._day = ""
        self._count = 0

    @staticmethod
    def limit() -> int | None:
        raw = os.getenv("AI_DAILY_REQUEST_LIMIT", "").strip()
        return int(raw) if raw else None

    def take(self) -> bool:
        """Count one run; False when today's cap is already used up."""
        limit = self.limit()
        today = datetime.now(UTC).date().isoformat()
        with self._lock:
            if today != self._day:
                self._day, self._count = today, 0
            if limit is not None and self._count >= limit:
                return False
            self._count += 1
            return True

    def reset(self) -> None:
        with self._lock:
            self._day, self._count = "", 0

    def exhausted(self) -> bool:
        """Read the budget without consuming a run, including a UTC rollover."""
        limit = self.limit()
        today = datetime.now(UTC).date().isoformat()
        with self._lock:
            count = self._count if self._day == today else 0
            return limit is not None and count >= limit


daily_cap = DailyCap()

# Keep the entire Google -> Gemma handoff within the existing local-mode
# backend deadlines (33 / 48 / 125 s), including the first Google call.
LOCAL_DEADLINES = {"assess": 30.0, "reply": 45.0, "feedback": 120.0}
# Real Gemini diagnostics exceeded the former 5-second assessment cutoff.
# Include short overload retries without extending the outer handoff deadline.
CLOUD_DEADLINES = {"assess": 10.0, "reply": 12.0, "feedback": 25.0}

# The full chain's one budget per request. These follow AI_LOCAL_INFERENCE like
# the backend's own waits (30 / 45 / 120 s inside 33 / 48 / 125 s; without it
# 5 / 8 / 25 s inside 7 / 10 / 30 s), so the backend never hangs up first.
CHAIN_DEADLINES = {
    "assess": ASSESS_TIMEOUT_SECONDS,
    "reply": REPLY_TIMEOUT_SECONDS,
    "feedback": FEEDBACK_TIMEOUT_SECONDS,
}
# The providers' own shares end within the budget. This backstop, still inside
# the backend's wait, covers whatever happens around them.
CHAIN_GRACE_SECONDS = 0.5

app = FastAPI(title="Agora Mind AI service", version="0.1.0")


@app.exception_handler(RequestValidationError)
async def validation_error(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Only loc, msg and type, like the backend: the input is never echoed.
    detail = [
        {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
        for e in exc.errors()
    ]
    return JSONResponse(
        {"detail": detail}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
    )


@app.get("/health")
def health() -> dict[str, object]:
    """Always 200: the model status is data, not an error.

    `model` is the model selected for the next request, or null if unconfigured;
    `model_configured` is what the backend reads to decide whether live
    practice is available at all.
    """
    route = [None, *fallback_models()]
    # All of them paused: the primary, which is what a pause returns to.
    model = (
        next((name for name in route if available(name)), None) or configured_model()
    )
    result: dict[str, object] = {
        "status": "ok",
        "model": model or None,
        "model_configured": model_configured(),
    }
    # Local Gemma may also be the configured primary. Only an actual handoff
    # signals slower responses; the model's name alone cannot tell the UI.
    if local_fallback_active() or (
        model != configured_model()
        and model in fallback_models()
        and model.startswith("ollama:")
    ):
        result["degraded"] = True
    return result


def available(name: str | None) -> bool:
    """Whether to try this provider now (None: the primary)."""
    if name is None:
        overloaded = busy_pause.active() and (
            chain_enabled() or busy_fallback_enabled()
        )
        return not (quota_pause.active() or daily_cap.exhausted() or overloaded)
    if name.startswith("groq:"):  # a cloud run too: it counts against the cap
        return not (backup_pause.active() or daily_cap.exhausted())
    return not (chain_enabled() and local_pause.active())


def _pause(reason: str, retry_after: float | None) -> None:
    """Start the cooldown of the provider that just failed."""
    if using_local_fallback():
        local_pause.start(retry_after)
    elif using_fallback():
        backup_pause.start(
            retry_after,
            setting=(
                "AI_BACKUP_BUSY_COOLDOWN_SECONDS"
                if reason not in ("quota", "misconfigured")
                else None
            ),
        )
    elif reason == "quota":
        quota_pause.start(retry_after)
    else:
        busy_pause.start(retry_after)


def _failure(exc: Exception, status_code: int, detail: str) -> HTTPException:
    """The contract's error for this failure: one that lets the next provider
    try, after starting this one's cooldown, or a final one."""
    reason = handoff_reason(exc)
    if reason is None:
        return HTTPException(status_code, detail)
    _pause(reason, getattr(exc, "retry_after", None))
    if chain_enabled():
        return ProviderUnavailable(status_code, detail, reason)
    return QuotaExceeded() if reason == "quota" else ProviderBusy()


def _agent_has_model(agent: Agent) -> bool:
    """Whether a run of this agent would have a model to use.

    In production that is just model_configured(). In tests an
    override(model=...) counts too: _has_model is the library's own check
    for exactly that, so a test double is never mistaken for "no model".
    """
    if model_configured():
        return True
    has_model = getattr(agent, "_has_model", None)
    return bool(has_model) and bool(has_model(None))


async def run_agent(
    endpoint: str,
    agent: Agent,
    prompt: str,
    deps: object,
    limits: UsageLimits,
    timeout: float,
    history=None,
) -> AgentRunResult:
    """One agent run with the daily cap, a deadline and the Lecture 9 mapping.

    Online-only: with no model configured (and no test override) the endpoint
    refuses at once with 503, before the cap or any run. There is no scripted
    answer to fall back to.
    """
    if not _agent_has_model(agent):
        logger.warning("%s refused: no AI model configured", endpoint)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "AI model is not configured"
        )
    if not using_local_fallback() and not daily_cap.take():
        logger.warning("%s refused: daily cap reached", endpoint)
        raise QuotaExceeded()  # local Gemma, if there is one, may still answer
    if (share := stage_timeout()) is not None:
        timeout = share
    elif using_fallback():
        timeout = LOCAL_DEADLINES[endpoint]
    elif model_name().startswith("google:"):
        timeout = CLOUD_DEADLINES[endpoint]
    started = time.monotonic()
    try:
        async with asyncio.timeout(timeout):
            result = await run_model(endpoint, agent, prompt, deps, limits, history)
    except UsageLimitExceeded as exc:  # 429 is the contract's budget signal
        logger.warning("%s refused: usage limit", endpoint)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "AI budget exceeded"
        ) from exc
    except UnexpectedModelBehavior as exc:  # still invalid after the retries
        logger.warning("%s failed: invalid output after retries", endpoint)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "AI returned invalid output"
        ) from exc
    except UserError as exc:  # model name not recognised, missing provider URL, etc.
        logger.warning("%s failed: model misconfigured", endpoint)
        raise _failure(
            exc, status.HTTP_500_INTERNAL_SERVER_ERROR, "AI model misconfigured"
        ) from exc
    except ModelHTTPError as exc:  # the provider answered with an error status
        logger.warning("%s failed: provider status_code=%d", endpoint, exc.status_code)
        detail = (
            "AI model misconfigured"
            if exc.status_code in (401, 403)
            else "AI provider failed"
        )
        raise _failure(exc, status.HTTP_500_INTERNAL_SERVER_ERROR, detail) from exc
    except ModelAPIError as exc:  # no answer at all, e.g. the provider is down
        logger.warning("%s failed: provider unreachable", endpoint)
        raise _failure(
            exc, status.HTTP_500_INTERNAL_SERVER_ERROR, "AI provider failed"
        ) from exc
    except TimeoutError as exc:
        logger.warning("%s failed: deadline of %.1f s passed", endpoint, timeout)
        raise _failure(
            exc, status.HTTP_504_GATEWAY_TIMEOUT, "AI model timed out"
        ) from exc
    finally:
        route = "local-fallback" if using_local_fallback() else "backup"
        logger.info(
            "%s finished: route=%s model=%s elapsed_ms=%.0f",
            endpoint,
            route if using_fallback() else "primary",
            model_name(),
            (time.monotonic() - started) * 1000,
        )
    usage = result.usage  # counts only: never the user's text or a key
    logger.info(
        "%s ok: requests=%d tokens=%d model=%s",
        endpoint,
        usage.requests,
        usage.total_tokens,
        model_name(),
    )
    return result


async def with_quota_fallback(endpoint: str, operation: Callable[[], Awaitable]):
    """Run the operation on the first provider that can answer, one at a time.

    Each provider gets one stage, with bounded retries inside it, and all share
    one deadline. What moves on is decided by handoff_reason: invalid output,
    a refusal, a rejected request or the primary's bad credentials never do. No backend
    write happens here, so nothing is stored twice.
    """
    if not chain_enabled() and not fallback_models():
        return await operation()
    chain = chain_enabled()
    seconds = (CHAIN_DEADLINES if chain else LOCAL_DEADLINES)[endpoint]
    try:
        async with asyncio.timeout(seconds + (CHAIN_GRACE_SECONDS if chain else 0)):
            return await _first_answer(endpoint, operation, Budget(seconds))
    except UserError as exc:
        raise HTTPException(500, "AI model misconfigured") from exc
    except TimeoutError as exc:
        raise HTTPException(504, "AI model timed out") from exc


async def _first_answer(
    endpoint: str, operation: Callable[[], Awaitable], budget: Budget
):
    route = [None, *fallback_models()]
    failure: ProviderUnavailable | None = None
    for position, name in enumerate(route):
        if not available(name):
            capped = daily_cap.exhausted() and not (name or "").startswith("ollama:")
            logger.info(
                "%s skipping provider: model=%s reason=%s",
                endpoint,
                name or configured_model(),
                "daily_cap" if capped else "cooldown",
            )
            continue
        timeout = None
        if chain_enabled():
            later = sum(available(other) for other in route[position + 1 :])
            timeout = budget.stage(endpoint, name, 1 + later)
            if timeout <= 0:
                break
        try:
            with select_model(name, timeout):
                return await _run_selected(operation)
        except ProviderUnavailable as exc:
            failure = exc
            logger.warning(
                "%s provider unavailable: model=%s reason=%s remaining_ms=%.0f",
                endpoint,
                name or configured_model(),
                exc.reason,
                budget.remaining() * 1000,
            )
            if not chain_enabled():
                why = (
                    "quota exhausted" if exc.reason == "quota" else "Google overloaded"
                )
                logger.info("%s switching to local model: %s", endpoint, why)
    if failure is None and daily_cap.exhausted():
        failure = QuotaExceeded()
    logger.warning("%s failed: no provider can answer", endpoint)
    raise failure or HTTPException(500, "AI provider failed")


async def _run_selected(operation: Callable[[], Awaitable]):
    """The operation on the selected model. For Gemma the topic classifier is a
    separate agent that must run locally too: its override is request-local."""
    if not using_local_fallback():
        return await operation()
    if not local_ollama():
        raise HTTPException(500, "AI model misconfigured")
    with topic_agent.override(model=build_model()):
        return await operation()


@app.post("/reply")
async def reply(body: ReplyRequest) -> ReplyResponse:
    return await with_quota_fallback("reply", lambda: _reply(body))


async def _reply(body: ReplyRequest) -> ReplyResponse:
    backup = backup_agents()
    agent, prompt, history = reply_turn(body, backup_agent=backup and backup.reply)
    try:
        try:
            result = await run_agent(
                "reply",
                agent,
                prompt,
                body,
                REPLY_LIMITS,
                REPLY_TIMEOUT_SECONDS,
                history=history,
            )
        except HTTPException as exc:
            # Note 10: a reply that fails validation even after the retries
            # falls back to a safe, in-character, contract-valid reply instead
            # of a 502 — the round still goes through. Any other failure (no
            # model, budget, timeout, provider) still answers as run_agent said.
            if exc.status_code != status.HTTP_502_BAD_GATEWAY:
                raise
            logger.warning("reply failed validation; using the safe reply")
            return ReplyResponse(message=fallback_reply(body))
    finally:
        # The topic classification started with the conversation run; drop
        # it now, whether the reply succeeded or failed, so no task is left
        # running (or un-awaited) after the request.
        await discard_topic_check()
    message = result.output if isinstance(result.output, str) else result.output.message
    if message == OFF_TOPIC:
        raise HTTPException(422, "message_not_relevant")
    return ReplyResponse(message=message)


@app.post("/assess")
async def assess(body: AssessRequest) -> AssessOutput:
    return await with_quota_fallback("assess", lambda: _assess(body))


async def _assess(body: AssessRequest) -> AssessOutput:
    backup = backup_agents()
    agent = backup.assess if backup else assess_agent
    try:
        result = await run_agent(
            "assess",
            agent,
            assess_module.build_prompt(body),
            body,
            ASSESS_LIMITS,
            ASSESS_TIMEOUT_SECONDS,
        )
    except HTTPException as exc:
        # Note 10: an unratable message rates WEAK, never "invalid" — even
        # when the model's output cannot be used at all.
        if exc.status_code != status.HTTP_502_BAD_GATEWAY:
            raise
        logger.warning("assess failed validation; rating the message WEAK")
        return AssessOutput(strength="WEAK", basis="NONE")
    return result.output


@app.post("/feedback")
async def feedback(body: FeedbackRequest) -> FeedbackResponse:
    return await with_quota_fallback("feedback", lambda: _feedback(body))


async def _feedback(body: FeedbackRequest) -> FeedbackResponse:
    backup = backup_agents()
    agent = backup.feedback if backup else feedback_agent
    prompt = feedback_module.build_prompt(body)
    if local_ollama():
        numbers = ", ".join(str(r.number) for r in body.rounds)
        prompt = (
            f"Write exactly {len(body.rounds)} round notes. Their round numbers "
            f"in order are [{numbers}]. For each note select the exact passage "
            "from THAT round's user_message which shows its tactic. The app will "
            "put the tactic and quote together for the reader. Write your advice "
            "in the summary fields. Attribute actions to the person who took them. "
            "A personal reason is JUSTIFY. A conditional exchange is TRADE. "
            "For NO_DEAL, suggest a next move without implying an agreement. "
            f"Keep every field brief.\n{prompt}"
        )
    result = await run_agent(
        "feedback",
        agent,
        prompt,
        body,
        FEEDBACK_LIMITS,
        FEEDBACK_TIMEOUT_SECONDS,
    )
    # The model never writes `model`: the service adds the one in effect.
    return FeedbackResponse(**result.output.model_dump(), model=model_name())
