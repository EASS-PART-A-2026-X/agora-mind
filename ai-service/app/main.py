"""Agora Mind AI service: the counterpart's words, the argument's strength and
the coach feedback.

Only the backend calls it. It stores nothing. Failures map to the statuses in
CLAUDE.md ("AI service contract"), and `detail` is always a fixed sentence,
never the exception's text.
"""

import asyncio
import logging
import os
import threading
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
from app.reply_agent import (
    OFF_TOPIC,
    REPLY_LIMITS,
    REPLY_TIMEOUT_SECONDS,
    local_ollama,
    model_name,
    reply_turn,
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


daily_cap = DailyCap()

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
def health() -> dict[str, str]:
    return {"status": "ok", "model": model_name()}


async def run_agent(
    endpoint: str,
    agent: Agent,
    prompt: str,
    deps: object,
    limits: UsageLimits,
    timeout: float,
    history=None,
) -> AgentRunResult:
    """One agent run with the daily cap, a deadline and the Lecture 9 mapping."""
    if not daily_cap.take():
        logger.warning("%s refused: daily cap reached", endpoint)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "AI budget exceeded")
    try:
        async with asyncio.timeout(timeout):
            result = await agent.run(
                prompt, message_history=history, deps=deps, usage_limits=limits
            )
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
    usage = result.usage  # counts only: never the user's text or a key
    logger.info(
        "%s ok: requests=%d tokens=%d", endpoint, usage.requests, usage.total_tokens
    )
    return result


@app.post("/reply")
async def reply(body: ReplyRequest) -> ReplyResponse:
    agent, prompt, history = reply_turn(body)
    result = await run_agent(
        "reply",
        agent,
        prompt,
        body,
        REPLY_LIMITS,
        REPLY_TIMEOUT_SECONDS,
        history=history,
    )
    message = result.output if isinstance(result.output, str) else result.output.message
    if message == OFF_TOPIC:
        raise HTTPException(422, "message_not_relevant")
    return ReplyResponse(message=message)


@app.post("/assess")
async def assess(body: AssessRequest) -> AssessOutput:
    result = await run_agent(
        "assess",
        assess_agent,
        assess_module.build_prompt(body),
        body,
        ASSESS_LIMITS,
        ASSESS_TIMEOUT_SECONDS,
    )
    return result.output


@app.post("/feedback")
async def feedback(body: FeedbackRequest) -> FeedbackResponse:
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
        feedback_agent,
        prompt,
        body,
        FEEDBACK_LIMITS,
        FEEDBACK_TIMEOUT_SECONDS,
    )
    # The model never writes `model`: the service adds the one in effect.
    return FeedbackResponse(**result.output.model_dump(), model=model_name())
