"""Request-local model selection, provider cooldowns and the fallback policy.

Two modes share this module and the one walk in app/main.py:
- AI_BACKUP_MODEL set: the full chain, Gemini -> Groq -> local Gemma. Any
  temporary failure moves on (quota, overload, 5xx, no connection, timeout).
- AI_BACKUP_MODEL unset: the earlier Gemini -> local Gemma handoff, on quota
  and (opt-in) on overload only.

No environment mutation: concurrent requests keep their own model and validators.
Cooldowns are process-local, like the daily budget: each worker process learns
about a failed provider on its own. They never store user content.
"""

import asyncio
import logging
import os
import random
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

from fastapi import HTTPException
from pydantic_ai import Agent, ModelAPIError, ModelHTTPError, UserError
from pydantic_ai.exceptions import ModelRateLimitError
from pydantic_ai.usage import RunUsage, UsageLimits

logger = logging.getLogger("ai-service")

_selected: ContextVar[str | None] = ContextVar("agora_selected_model", default=None)
_stage_timeout: ContextVar[float | None] = ContextVar(
    "agora_stage_timeout", default=None
)
_local_active_lock = threading.Lock()
_local_active_count = 0


def local_fallback_active() -> bool:
    """A local handoff is still running, even if a cloud cooldown has expired."""
    with _local_active_lock:
        return _local_active_count > 0


# The longest a provider may ask us to stay away (a daily quota). Whatever it
# sends, it is tried again after this: no provider is ever blocked for good.
MAX_COOLDOWN_SECONDS = 24 * 60 * 60.0

# The most one cloud provider may use of a request's single time budget, per
# endpoint. What is left goes to the providers after it.
PRIMARY_TIMEOUTS = {"assess": 8.0, "reply": 9.0, "feedback": 25.0}
BACKUP_TIMEOUTS = {"assess": 5.0, "reply": 6.0, "feedback": 20.0}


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


def backup_model() -> str:
    """The Groq model between Gemini and local Gemma. Naming it is what turns
    the full chain on. Groq only: never silently choose another paid provider."""
    name = os.getenv("AI_BACKUP_MODEL", "").strip()
    if (
        configured_model().startswith("google:")
        and name.startswith("groq:")
        and name != "groq:"
    ):
        return name
    return ""


def chain_enabled() -> bool:
    return bool(backup_model())


def fallback_models() -> list[str]:
    """The providers after the primary, in order. A Groq model without a key
    can never answer, so it is left out instead of failing every request."""
    backup = backup_model() if os.getenv("GROQ_API_KEY", "").strip() else ""
    return [name for name in (backup, fallback_model()) if name]


def configuration_warnings() -> list[str]:
    """What is wrong with the chain's settings, for the log at startup."""
    if not os.getenv("AI_BACKUP_MODEL", "").strip():
        return []
    if not chain_enabled():
        return ["AI_BACKUP_MODEL ignored: it needs groq:<model> and a google: AI_MODEL"]
    problems = []
    if not os.getenv("GROQ_API_KEY", "").strip():
        problems.append("Groq backup skipped: GROQ_API_KEY is not set")
    if not fallback_model():
        problems.append("no local backup: AI_FALLBACK_MODEL is not a local Gemma")
    elif os.getenv("AI_LOCAL_INFERENCE") != "1":
        problems.append(
            "AI_LOCAL_INFERENCE is not 1: the backend's short waits leave local "
            "Gemma almost no time"
        )
    return problems


def using_fallback() -> bool:
    return _selected.get() is not None


def using_local_fallback() -> bool:
    return using_fallback() and active_model().startswith("ollama:")


@contextmanager
def select_model(name: str | None, timeout: float | None = None):
    """Use this model (None: the primary) for the work inside, and give it at
    most `timeout` seconds (None: the endpoint's own deadline)."""
    global _local_active_count
    selected, limit = _selected.set(name), _stage_timeout.set(timeout)
    local = bool(name and name.startswith("ollama:"))
    if local:
        with _local_active_lock:
            _local_active_count += 1
    try:
        yield
    finally:
        if local:
            with _local_active_lock:
                _local_active_count -= 1
        _stage_timeout.reset(limit)
        _selected.reset(selected)


def select_fallback():
    return select_model(fallback_model())


def stage_timeout() -> float | None:
    return _stage_timeout.get()


class ProviderUnavailable(HTTPException):
    """This provider can't answer now, but the next one may. If none can, this
    is the error the caller sees, so it already follows the contract."""

    def __init__(self, status_code: int, detail: str, reason: str) -> None:
        super().__init__(status_code, detail)
        self.reason = reason


class QuotaExceeded(ProviderUnavailable):
    def __init__(self) -> None:
        super().__init__(429, "AI budget exceeded", "quota")


class ProviderBusy(ProviderUnavailable):
    def __init__(self) -> None:
        super().__init__(503, "AI provider busy", "overloaded")


def busy_fallback_enabled() -> bool:
    """Explicitly enable local handoff on Google overload, independently of quota."""
    return os.getenv("AI_FALLBACK_ON_OVERLOAD", "0").strip() == "1"


class QuotaPause:
    """A provider's cooldown: skip it until the pause ends, then try it again."""

    def __init__(
        self, setting: str = "AI_QUOTA_COOLDOWN_SECONDS", default: int = 60
    ) -> None:
        self._lock = threading.Lock()
        self._until = 0.0
        self._setting = setting
        self._default = default

    def active(self) -> bool:
        with self._lock:
            return monotonic() < self._until

    def start(
        self, retry_after: float | None = None, *, setting: str | None = None
    ) -> None:
        """Pause for as long as the provider asked, or for the default.

        A 429 can be RPM, TPM or RPD. Do not guess which, or permanently
        disable a provider on a short burst. Operators can change the default.
        An optional setting separates a temporary-failure pause from quota.
        """
        seconds = retry_after
        if seconds is None:
            seconds = float(
                (os.getenv(setting, "").strip() if setting else "")
                or os.getenv(self._setting, "").strip()
                or self._default
            )
        seconds = min(max(1.0, seconds), MAX_COOLDOWN_SECONDS)
        with self._lock:
            # Requests in flight together can fail in any order: a later, shorter
            # pause must not cut short what the provider asked for.
            self._until = max(self._until, monotonic() + seconds)


quota_pause = QuotaPause()
busy_pause = QuotaPause("AI_BUSY_COOLDOWN_SECONDS")
# One pause per backup: it needs no quota/overload distinction. Gemma's is
# short, because a first timeout is often just the model loading.
backup_pause = QuotaPause("AI_BACKUP_COOLDOWN_SECONDS")
local_pause = QuotaPause("AI_LOCAL_COOLDOWN_SECONDS", 15)


class Budget:
    """One request's time, shared by every provider it tries."""

    def __init__(self, seconds: float) -> None:
        self._deadline = monotonic() + seconds

    def remaining(self) -> float:
        return self._deadline - monotonic()

    def stage(self, endpoint: str, name: str | None, providers_left: int) -> float:
        """Seconds for this provider: its cap, but never more than a fair share
        of what is left. Local Gemma has no cap: it gets all the rest."""
        share = self.remaining() / max(1, providers_left)
        if name is None:
            return min(
                share, _timeouts("AI_PRIMARY_TIMEOUTS", PRIMARY_TIMEOUTS)[endpoint]
            )
        if name.startswith("groq:"):
            return min(
                share, _timeouts("AI_BACKUP_TIMEOUTS", BACKUP_TIMEOUTS)[endpoint]
            )
        return share


def _timeouts(setting: str, default: dict[str, float]) -> dict[str, float]:
    """Seconds for assess,reply,feedback, such as "8,9,25"; else the default."""
    raw = os.getenv(setting, "").strip()
    if not raw:
        return default
    try:
        values = [float(part) for part in raw.split(",")]
    except ValueError:
        values = []
    if len(values) != 3 or not all(0 < value < 1000 for value in values):
        logger.warning("%s ignored: expected three numbers of seconds", setting)
        return default
    return dict(zip(("assess", "reply", "feedback"), values, strict=True))


def handoff_reason(exc: Exception) -> str | None:
    """Why the next provider should be tried, or None when this is the answer.

    Never for invalid output, a refusal or a used-up token budget: those don't
    reach this function (see run_agent). A wrong key or model name on the
    primary stays a visible error. On a backup it moves on: we are only there
    because the primary is down, and a broken backup must not block a good one.
    A rejected request (400, 413, 422) is an error on every provider.
    """
    code = exc.status_code if isinstance(exc, ModelHTTPError) else None
    if not chain_enabled():
        if not fallback_model() or using_fallback():
            return None
        if code == 429:
            return "quota"
        return "overloaded" if code == 503 and busy_fallback_enabled() else None
    if isinstance(exc, UserError) or code in (401, 403, 404):
        return "misconfigured" if using_fallback() else None
    if code in (402, 429) or isinstance(exc, ModelRateLimitError):
        return "quota"
    if code is not None:  # 498 is Groq's "over capacity"
        return "unavailable" if code >= 500 or code in (408, 498) else None
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "unreachable" if isinstance(exc, ModelAPIError) else None


def busy_retries() -> int:
    """At most two extra requests; unset preserves immediate overload handoff."""
    try:
        return max(0, min(2, int(os.getenv("AI_BUSY_RETRIES", "0"))))
    except ValueError:
        return 0


def backup_retries() -> int:
    """One optional retry of a transient Groq HTTP failure, within its share."""
    try:
        return max(0, min(1, int(os.getenv("AI_BACKUP_RETRIES", "0"))))
    except ValueError:
        return 0


def provider_reason(exc: ModelHTTPError) -> str:
    """Classify known overload messages without logging any provider body."""
    body = exc.body
    if isinstance(body, dict):
        error = body.get("error", body)
        if isinstance(error, dict):
            message = error.get("message", "")
            if isinstance(message, str):
                if "high demand" in message.lower():
                    return "high_demand"
                if "overload" in message.lower():
                    return "overloaded"
    return "unknown"


async def run_model(
    endpoint: str,
    agent: Agent,
    prompt: str,
    deps: object,
    limits: UsageLimits,
    history=None,
):
    """Bounded cloud retries inside the caller's single deadline.

    With a handoff on overload, zero to two short retries, then the next model.
    Otherwise keep the existing single short retry. No nested SDK retries.
    Share usage across attempts. Pydantic AI counts successful responses but
    not HTTP failures, so count the rejected request before another attempt.
    Groq may retry one 408, 498 or 5xx before falling through to Gemma.
    Quota and authentication errors are returned immediately to the caller.
    """
    usage = RunUsage()
    handoff = not using_fallback() and (
        chain_enabled() or bool(busy_fallback_enabled() and fallback_model())
    )
    groq = chain_enabled() and using_fallback() and active_model().startswith("groq:")
    retries = backup_retries() if groq else busy_retries() if handoff else 1
    for attempt in range(retries + 1):
        started = monotonic()
        try:
            result = await agent.run(
                prompt,
                message_history=history,
                deps=deps,
                usage_limits=limits,
                usage=usage,
            )
            logger.info(
                "%s provider_attempt: model=%s attempt=%d status=200 elapsed_ms=%.0f",
                endpoint,
                active_model(),
                attempt + 1,
                (monotonic() - started) * 1000,
            )
            return result
        except ModelHTTPError as exc:
            usage.requests += 1
            logger.warning(
                "%s provider_attempt: model=%s attempt=%d status=%d "
                "reason=%s elapsed_ms=%.0f",
                endpoint,
                active_model(),
                attempt + 1,
                exc.status_code,
                provider_reason(exc),
                (monotonic() - started) * 1000,
            )
            google_retry = (
                active_model().startswith("google:") and exc.status_code == 503
            )
            groq_retry = groq and (
                exc.status_code in (408, 498) or exc.status_code >= 500
            )
            if attempt >= retries or not (google_retry or groq_retry):
                raise
            if groq:
                # Don't retry before the provider permits, or tie up its whole
                # share waiting. A longer requested pause belongs to handoff.
                retry_after = getattr(exc, "retry_after", None)
                if retry_after is not None and retry_after > 1:
                    raise
                delay = max(0.35 + random.uniform(0, 0.1), retry_after or 0)
                logger.warning(
                    "%s provider transient failure; retrying Groq once delay_ms=%.0f",
                    endpoint,
                    delay * 1000,
                )
            elif handoff:
                delay = (0.35, 0.75)[attempt] + random.uniform(0, 0.1)
                logger.warning(
                    "%s provider busy; retrying Google attempt=%d/%d delay_ms=%.0f",
                    endpoint,
                    attempt + 2,
                    retries + 1,
                    delay * 1000,
                )
            else:
                delay = 0.25
                logger.warning("%s provider busy; retrying Google once", endpoint)
            await asyncio.sleep(delay)
