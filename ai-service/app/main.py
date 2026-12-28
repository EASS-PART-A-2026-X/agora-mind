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
from app.local_agents import local_agents
from app.model_routing import (
    QuotaExceeded,
    fallback_model,
    quota_pause,
    run_model,
    select_fallback,
    using_fallback,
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
CLOUD_DEADLINES = {"assess": 5.0, "reply": 8.0, "feedback": 25.0}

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
    model = model_name()
    if fallback_model() and (quota_pause.active() or daily_cap.exhausted()):
        model = fallback_model()
    return {
        "status": "ok",
        "model": model or None,
        "model_configured": model_configured(),
    }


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
    if not using_fallback() and not daily_cap.take():
        logger.warning("%s refused: daily cap reached", endpoint)
        if fallback_model():
            raise QuotaExceeded()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "AI budget exceeded")
    if using_fallback():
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
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, "AI model misconfigured"
        ) from exc
    except ModelHTTPError as exc:  # the provider answered with an error status
        logger.warning("%s failed: provider status_code=%d", endpoint, exc.status_code)
        if exc.status_code == 429 and fallback_model() and not using_fallback():
            quota_pause.start()
            raise QuotaExceeded() from exc
        detail = (
            "AI model misconfigured"
            if exc.status_code in (401, 403)
            else "AI provider failed"
        )
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail) from exc
    except ModelAPIError as exc:  # no answer at all, e.g. the provider is down
        logger.warning("%s failed: provider unreachable", endpoint)
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, "AI provider failed"
        ) from exc
    except TimeoutError as exc:
        logger.warning("%s failed: deadline of %.1f s passed", endpoint, timeout)
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT, "AI model timed out"
        ) from exc
    finally:
        logger.info(
            "%s finished: route=%s elapsed_ms=%.0f",
            endpoint,
            "local-fallback" if using_fallback() else "primary",
            (time.monotonic() - started) * 1000,
        )
    usage = result.usage  # counts only: never the user's text or a key
    logger.info(
        "%s ok: requests=%d tokens=%d", endpoint, usage.requests, usage.total_tokens
    )
    return result


async def with_quota_fallback(endpoint: str, operation: Callable[[], Awaitable]):
    """Retry once on local Gemma for quota exhaustion, never for bad output,
    credentials, provider outages or timeouts. No backend write happens here.
    """
    if not fallback_model():
        return await operation()
    try:
        async with asyncio.timeout(LOCAL_DEADLINES[endpoint]):
            if not quota_pause.active() and not daily_cap.exhausted():
                try:
                    return await operation()
                except QuotaExceeded:
                    logger.info(
                        "%s switching to local model: quota exhausted", endpoint
                    )
            with select_fallback():
                if not local_ollama():
                    raise HTTPException(500, "AI model misconfigured")
                # The local topic classifier is a separate agent, and must
                # use Gemma too. override is request-local in Pydantic AI.
                with topic_agent.override(model=build_model()):
                    return await operation()
    except UserError as exc:
        raise HTTPException(500, "AI model misconfigured") from exc
    except TimeoutError as exc:
        raise HTTPException(504, "AI model timed out") from exc


@app.post("/reply")
async def reply(body: ReplyRequest) -> ReplyResponse:
    return await with_quota_fallback("reply", lambda: _reply(body))


async def _reply(body: ReplyRequest) -> ReplyResponse:
    local = local_agents(model_name()).reply if using_fallback() else None
    agent, prompt, history = reply_turn(body, local_agent=local)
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
    agent = local_agents(model_name()).assess if using_fallback() else assess_agent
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
    agent = local_agents(model_name()).feedback if using_fallback() else feedback_agent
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
