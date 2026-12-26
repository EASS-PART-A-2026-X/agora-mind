"""Backend -> ai-service client (CLAUDE.md, "Calling the AI service").

The backend keeps its own copy of the AI service's response models and
validates every body: the AI service is untrusted input like any other.

Online-only: live negotiation needs the AI service. With AI_SERVICE_URL empty
there are no AI calls and no scripted stand-in: /reply, /assess and /feedback
all raise 503 "AI service unavailable" at once, and the round or fork writes
nothing. With it set, a failed AI call is a clear error, not a fallback
answer (Lecture 9):
- `/assess`: a 502 (the model's rating failed its validator, which a user's
  text can cause) rates the message WEAK: an unratable message is WEAK, never
  "invalid" (note 10). Anything else (refused, DNS, any timeout, any other
  status, a broken body) is a 503 "AI service unavailable".
- `/reply`: a 502 is the safe fallback reply (`fallback_reply`): it states
  exactly the offer the backend computed, so the round still goes through.
  Refused, DNS, any timeout, any other status, a broken body is a 503.
- `/feedback`: a 503 ("AI service unavailable") or a 502 ("AI service
  returned invalid output").
Timeouts and retries follow the "Timeouts" table.
"""

import logging
import os
import time
from collections.abc import Callable, Iterator
from typing import Annotated, Any, Literal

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

from app.models import REPHRASE_MESSAGE, Assessment, FeedbackReview, Strength

logger = logging.getLogger("agora.ai_client")

# /reply: connect fast, and give up before the frontend's 40 s does.
REPLY_TIMEOUT = httpx.Timeout(connect=2.0, read=10.0, write=5.0, pool=2.0)
REPLY_RETRY_DELAY = 0.5  # one retry, only when the connection itself failed

# /assess: the service's deadline is 5 s; the read waits a little more. Same
# retry rule as /reply. Worst case about 11.5 s, then "unavailable".
ASSESS_TIMEOUT = httpx.Timeout(connect=2.0, read=7.0, write=5.0, pool=2.0)

# /feedback: the model may think for up to 25 s; the read waits a little more.
FEEDBACK_TIMEOUT = httpx.Timeout(connect=2.0, read=30.0, write=5.0, pool=2.0)
LOCAL_INFERENCE = os.getenv("AI_LOCAL_INFERENCE") == "1"
if LOCAL_INFERENCE:
    ASSESS_TIMEOUT = httpx.Timeout(connect=2.0, read=33.0, write=5.0, pool=2.0)
    REPLY_TIMEOUT = httpx.Timeout(connect=2.0, read=48.0, write=5.0, pool=2.0)
    FEEDBACK_TIMEOUT = httpx.Timeout(connect=2.0, read=125.0, write=5.0, pool=2.0)
FEEDBACK_TRIES = 1 if LOCAL_INFERENCE else 3
FEEDBACK_WAITS = (0.5, 1.0)  # before the 2nd and the 3rd try
# Worth another try: nothing came back, or the service said "busy" / "slow".
RETRY_STATUSES = {503, 504}
UNAVAILABLE_STATUSES = {500, 503, 504, 429}  # then 503; any other error: 502

AI_UNAVAILABLE = "AI service unavailable"
AI_INVALID = "AI service returned invalid output"


def fallback_reply(request: dict[str, Any]) -> str:
    """A safe, in-character, contract-valid reply for when the model's words
    fail validation (note 10: retry, then fall back — never a 502). It states
    exactly the offer the backend computed, so it can never invent a number,
    use a forbidden word, or run past two sentences; a final round ends with
    the fixed closing line. The reaction's opening is dropped on a final
    round, so the reply stays within two sentences. Round 1 never states
    the terms — they are already on the table on screen — so the fallback
    answers the user's opening point and asks what change they propose."""
    offers = request.get("offers_text", "")
    if request.get("round_number") == 1:
        return "I hear your point. What change are you proposing?"
    if request.get("final"):
        return f"My offer is {offers}. This is as far as I can go."
    opening = {
        "MOVED": "That's a fair point — I've improved my offer. ",
        "HEARD": "I hear your point. ",
        "HELD": "I hear you, but my offer stays as it is. ",
    }.get(request.get("reaction", "NONE"), "")
    return f"{opening}My offer is {offers}."


# Replaced in tests, so a retry doesn't really wait.
sleep = time.sleep


def ai_service_url() -> str:
    """AI_SERVICE_URL, read on each request. Empty (the default): no AI calls."""
    return os.getenv("AI_SERVICE_URL", "").strip()


class ReplyResponse(BaseModel):
    """Our copy of the AI service's /reply response."""

    model_config = ConfigDict(extra="ignore")

    message: str = Field(min_length=1, max_length=400)


class AssessOutput(BaseModel):
    """Our copy of the AI service's /assess response."""

    model_config = ConfigDict(extra="ignore")

    strength: Strength
    basis: Literal["EVIDENCE", "ALTERNATIVE", "TRADE", "VALUE", "NONE"]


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
                base_url=self.base_url,
                timeout=REPLY_TIMEOUT,
                transport=transport,
                # The ai-service is internal: never route it through an
                # egress proxy, and never let proxy env vars break client
                # construction (httpx chokes on bracketed IPv6 NO_PROXY
                # entries). The backend's other outbound calls are none.
                trust_env=False,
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

    def reply(self, request: dict[str, Any]) -> str:
        """The counterpart's words from /reply.

        Without AI_SERVICE_URL there is no answer at all: 503 "AI service
        unavailable" (online-only; there is no scripted reply any more).

        Tries twice only when the connection failed (refused, DNS, connect
        timeout): then nothing reached the model. A read timeout, any error
        status or a broken body is not retried. A 502 (the model's words
        failed the service's validator, even after its retries) does not
        fail the round: the reply falls back to `fallback_reply`, which
        states the offer the backend computed. Any other failure is an
        HTTPException: 503 "AI service unavailable".
        """
        if self._http is None:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE)
        message, status_code = self._post_or_none(
            "reply",
            request,
            REPLY_TIMEOUT,
            lambda content: ReplyResponse.model_validate_json(content).message,
        )
        if message is not None:
            return message
        if status_code == status.HTTP_502_BAD_GATEWAY:
            logger.warning("reply: model output invalid; using the safe reply")
            return fallback_reply(request)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE)

    def assess(self, request: dict[str, Any]) -> tuple[Assessment, Strength | None]:
        """The argument's rating from /assess, as (assessment, strength).

        Without AI_SERVICE_URL: 503 "AI service unavailable", with no call
        (online-only; the "unavailable" assessment is only for rounds saved
        before offers existed). A valid body: ("assessed", its strength). A
        502 (the model's rating failed the service's validator, which a user's
        text can cause): ("assessed", WEAK) — an unratable message rates WEAK,
        never "invalid" (note 10). Anything else (refused, DNS, any timeout,
        any other status, a body that breaks AssessOutput) is an HTTPException
        503 "AI service unavailable". The same retry rule as reply(): one
        retry only when the connection failed. Logs the cause, never user text.
        """
        if self._http is None:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE)
        strength, status_code = self._post_or_none(
            "assess",
            request,
            ASSESS_TIMEOUT,
            lambda content: AssessOutput.model_validate_json(content).strength,
        )
        if strength is not None:
            return Assessment.assessed, strength
        if status_code == status.HTTP_502_BAD_GATEWAY:
            logger.warning("assess: rating invalid; rating the message WEAK")
            return Assessment.assessed, Strength.WEAK
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE)

    def _post_or_none[T](
        self,
        endpoint: str,
        request: dict[str, Any],
        timeout: httpx.Timeout,
        parse: Callable[[bytes], T],
    ) -> tuple[T | None, int | None]:
        """(the parsed body, None), or (None, the error status if there was one)."""
        if self._http is None:
            return None, None
        for attempt in (1, 2):
            try:
                response = self._http.post(
                    f"/{endpoint}", json=request, timeout=timeout
                )
                if endpoint == "reply" and response.status_code == 422:
                    try:
                        unrelated = response.json() == {
                            "detail": "message_not_relevant"
                        }
                    except ValueError:
                        unrelated = False
                    if unrelated:
                        raise HTTPException(
                            422,
                            [
                                {
                                    "loc": ["body", "user_message"],
                                    "msg": REPHRASE_MESSAGE,
                                    "type": "message_not_relevant",
                                }
                            ],
                        )
                response.raise_for_status()
                return parse(response.content), None
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if attempt == 1:
                    logger.warning("%s: could not connect; retrying once", endpoint)
                    sleep(REPLY_RETRY_DELAY)
                    continue
                logger.warning("%s: could not connect", endpoint)
            except httpx.HTTPStatusError as exc:
                logger.warning(
                    "%s: ai-service answered %d", endpoint, exc.response.status_code
                )
                return None, exc.response.status_code
            except httpx.HTTPError as exc:  # read/write timeouts, protocol errors
                logger.warning("%s: %s", endpoint, type(exc).__name__)
            except ValidationError:
                logger.warning("%s: response broke the contract", endpoint)
            return None, None
        return None, None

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
