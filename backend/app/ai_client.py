"""Backend -> ai-service client (CLAUDE.md, "Calling the AI service").

The backend keeps its own copy of the AI service's response models and
validates every body: the AI service is untrusted input like any other.

`/reply` never fails the round: any problem returns None and the round falls
back to the scripted reply. `/feedback` has no fallback: a failure is a 503
("AI service unavailable") or a 502 ("AI service returned invalid output").
Timeouts and retries follow the "Timeouts" table.
"""

import logging
import os
import time
from collections.abc import Iterator
from typing import Annotated, Any

import httpx
from fastapi import Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from tenacity import (
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_chain,
    wait_fixed,
)

from app.models import FeedbackReview

logger = logging.getLogger("agora.ai_client")

# /reply: connect fast, and give up before the frontend's 30 s does.
REPLY_TIMEOUT = httpx.Timeout(connect=2.0, read=10.0, write=5.0, pool=2.0)
REPLY_RETRY_DELAY = 0.5  # one retry, only when the connection itself failed

# /feedback: the model may think for up to 25 s; the read waits a little more.
FEEDBACK_TIMEOUT = httpx.Timeout(connect=2.0, read=30.0, write=5.0, pool=2.0)
FEEDBACK_TRIES = 3
FEEDBACK_WAITS = (0.5, 1.0)  # before the 2nd and the 3rd try
# Worth another try: nothing came back, or the service said "busy" / "slow".
RETRY_STATUSES = {503, 504}
UNAVAILABLE_STATUSES = {500, 503, 504, 429}  # then 503; any other error: 502

AI_UNAVAILABLE = "AI service unavailable"
AI_INVALID = "AI service returned invalid output"

# Replaced in tests, so a retry doesn't really wait.
sleep = time.sleep


def ai_service_url() -> str:
    """AI_SERVICE_URL, read on each request. Empty (the default): no AI calls."""
    return os.getenv("AI_SERVICE_URL", "").strip()


class ReplyResponse(BaseModel):
    """Our copy of the AI service's /reply response."""

    model_config = ConfigDict(extra="ignore")

    message: str = Field(min_length=1, max_length=400)


class FeedbackResponse(FeedbackReview):
    """Our copy of the AI service's /feedback response."""

    model_config = ConfigDict(extra="ignore")

    model: str  # the AI_MODEL in effect, added by the service


def _worth_retrying(exc: BaseException) -> bool:
    if isinstance(exc, httpx.ConnectError | httpx.TimeoutException):
        return True  # refused, DNS, or any timeout
    return (
        isinstance(exc, httpx.HTTPStatusError)
        and exc.response.status_code in RETRY_STATUSES
    )


class AIClient:
    def __init__(
        self,
        base_url: str | None = None,
        transport: httpx.BaseTransport | None = None,  # tests pass MockTransport
    ) -> None:
        self.base_url = ai_service_url() if base_url is None else base_url
        self._http = (
            httpx.Client(
                base_url=self.base_url, timeout=REPLY_TIMEOUT, transport=transport
            )
            if self.base_url
            else None
        )

    @property
    def enabled(self) -> bool:
        return self._http is not None

    def close(self) -> None:
        if self._http is not None:
            self._http.close()

    def reply(self, request: dict[str, Any]) -> str | None:
        """The counterpart's words from /reply, or None to use the scripted ones.

        Tries twice only when the connection failed (refused, DNS, connect
        timeout): then nothing reached the model. A read timeout, any error
        status or a broken body is not retried.
        """
        if self._http is None:
            return None
        for attempt in (1, 2):
            try:
                response = self._http.post("/reply", json=request)
                response.raise_for_status()
                return ReplyResponse.model_validate_json(response.content).message
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if attempt == 1:
                    logger.warning("reply: could not connect; retrying once")
                    sleep(REPLY_RETRY_DELAY)
                    continue
                logger.warning("reply: could not connect; using the scripted reply")
            except httpx.HTTPStatusError as exc:
                logger.warning(
                    "reply: ai-service answered %d; using the scripted reply",
                    exc.response.status_code,
                )
            except httpx.HTTPError as exc:  # read/write timeouts, protocol errors
                logger.warning(
                    "reply: %s; using the scripted reply", type(exc).__name__
                )
            except ValidationError:
                logger.warning("reply: response broke the contract; using scripted")
            return None
        return None

    def feedback(self, request: dict[str, Any]) -> FeedbackResponse:
        """The coach's review from /feedback, validated, or an HTTPException:
        503 when the service can't answer, 502 when its answer can't be used.

        Up to 3 tries for refused, DNS, any timeout, 503 or 504 (0.5 s, then 1 s
        between them); nothing else is retried.
        """
        if self._http is None:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE)
        retrying = Retrying(
            retry=retry_if_exception(_worth_retrying),
            stop=stop_after_attempt(FEEDBACK_TRIES),
            wait=wait_chain(*(wait_fixed(w) for w in FEEDBACK_WAITS)),
            sleep=lambda seconds: sleep(seconds),  # looked up when called (tests)
            reraise=True,
        )
        try:
            response = retrying(self._post_feedback, request)
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            logger.warning("feedback: ai-service answered %d", code)
            if code in UNAVAILABLE_STATUSES or (code >= 500 and code != 502):
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE
                ) from None
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, AI_INVALID) from None
        except httpx.HTTPError as exc:  # refused, DNS, timeouts, broken connection
            logger.warning("feedback: %s", type(exc).__name__)
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE
            ) from None
        try:
            answer = FeedbackResponse.model_validate_json(response.content)
        except ValidationError:
            logger.warning("feedback: response broke the contract")
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, AI_INVALID) from None
        wanted = [rnd["number"] for rnd in request["rounds"]]
        if [note.number for note in answer.rounds] != wanted:
            logger.warning("feedback: round numbers don't match the try's")
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, AI_INVALID)
        return answer

    def _post_feedback(self, request: dict[str, Any]) -> httpx.Response:
        response = self._http.post("/feedback", json=request, timeout=FEEDBACK_TIMEOUT)
        response.raise_for_status()
        return response


def get_ai_client() -> Iterator[AIClient]:
    client = AIClient()
    try:
        yield client
    finally:
        client.close()


AIClientDep = Annotated[AIClient, Depends(get_ai_client)]
