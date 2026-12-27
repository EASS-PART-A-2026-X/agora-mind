"""HTTP calls to the negotiation backend. The only module that uses httpx.

One function per backend call the UI contract in CLAUDE.md uses. Every failure
leaves this module as a BackendError whose str() is a sentence the page can
show as is: words plus a next step ("States and errors" in the UI contract).
There are no retries.
"""

import atexit
import base64
import difflib
import json
import os
import re
import uuid
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from contextvars import ContextVar
from datetime import UTC, date, datetime, time
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Any, Literal, NotRequired, TypedDict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from PIL import Image, UnidentifiedImageError
from posthog import Posthog

STYLESHEET = Path(__file__).parent / "static" / "agora.css"


def asset_url(url: str) -> str:
    """Invalidate browser caches when a bundled visual changes."""
    relative = url.removeprefix("/app/static/")
    path = STYLESHEET.parent / relative
    version = sha256(path.read_bytes()).hexdigest()[:12]
    return f"{url}?v={version}"


def stylesheet_text() -> str:
    """Version all local visuals referenced by the shared stylesheet."""
    return re.sub(
        r"/app/static/[A-Za-z0-9_./-]+\.(?:webp|ttf)",
        lambda match: asset_url(match.group()),
        STYLESHEET.read_text(encoding="utf-8"),
    )


def architectural_frame() -> str:
    """Explicit decorative images, independent of body pseudo-elements."""
    source = asset_url("/app/static/images/corinthian-column.webp")
    columns = "".join(
        f'<div class="classical-column column-{side}">'
        f'<div class="column-cap"><img src="{source}" alt=""></div>'
        f'<div class="column-shaft" style="background-image:url({source})"></div>'
        "</div>"
        for side in ("left", "right")
    )
    return f'<div id="agora-architecture" aria-hidden="true">{columns}</div>'


def mobile_goals_html(goal: str, floor: str) -> str:
    """Aligned phone summary rows, escaping formatted custom unit labels."""
    return (
        '<div class="mobile-goal-line"><span>Your goal</span>'
        f"<strong>{escape(goal)}</strong></div>"
        '<div class="mobile-goal-line"><span>Your minimum</span>'
        f"<strong>{escape(floor)}</strong></div>"
    )


# "How it works" plays a short recording of the real app
# (frontend/static/how-it-works.mp4, recorded from a real practice
# session). If that recording is missing, the screen shows an animated
# slideshow built from real screenshots of the app instead.
HOW_IT_WORKS_VIDEO = Path(__file__).parent / "static" / "how-it-works.mp4"
HOW_IT_WORKS_SHOTS = Path(__file__).parent / "static" / "how-it-works"
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
DEMO_MODE = os.getenv("AGORA_DEMO", "") == "1"
TIMEOUT = httpx.Timeout(10.0, connect=2.0)
# A round or a fork waits for the AI service twice: /assess (the backend gives
# up after about 11.5 s) and /reply (about 14.5 s, then the safe fallback
# reply), so it gets longer than a read: 26 s of AI time plus the database work.
ROUND_TIMEOUT = httpx.Timeout(40.0, connect=2.0)
# Feedback: the backend may try the AI service 3 times (about 91.5 s at worst).
FEEDBACK_TIMEOUT = httpx.Timeout(100.0, connect=2.0)
if os.getenv("AI_LOCAL_INFERENCE") == "1":
    ROUND_TIMEOUT = httpx.Timeout(105.0, connect=2.0)
    FEEDBACK_TIMEOUT = httpx.Timeout(140.0, connect=2.0)
PAGE_SIZE = 100  # the backend's largest `limit`

# Streamlit reruns the page on every interaction, but keeps imported modules.
# Reuse one thread-safe client across sessions: httpx.request() builds a new
# connection pool and TLS context on every call, even for a loopback HTTP URL.
# Keep per-session headers and per-operation timeouts on individual requests.
# Backend calls must never inherit the host's proxy environment.
_backend_client = httpx.Client(trust_env=False, timeout=TIMEOUT)
atexit.register(_backend_client.close)

# --- anonymous analytics (PostHog), off unless POSTHOG_API_KEY is set ---
# Only screen names and the per-session id: never what the user typed. The
# session's id also goes to the backend as X-Analytics-Id on every call.
POSTHOG_DEFAULT_HOST = "https://eu.i.posthog.com"
ANALYTICS_HEADER = "X-Analytics-Id"
# Streamlit runs each session's script in its own thread: a ContextVar keeps
# one session's id from leaking into another's calls.
_analytics_id: ContextVar[str | None] = ContextVar("analytics_id", default=None)


def _make_posthog(key: str, host: str) -> Posthog | None:
    key = key.strip()
    if not key:
        return None
    return Posthog(key, host=host.strip() or POSTHOG_DEFAULT_HOST, disable_geoip=True)


_posthog = _make_posthog(
    os.getenv("POSTHOG_API_KEY", ""), os.getenv("POSTHOG_HOST", "")
)


@atexit.register
def _flush_analytics() -> None:
    """Send what is still queued when the frontend stops."""
    if _posthog is not None:
        try:
            _posthog.shutdown()
        except Exception:  # noqa: BLE001 - analytics never breaks anything
            pass


def analytics_enabled() -> bool:
    return _posthog is not None


def new_analytics_id() -> str:
    """A fresh anonymous id for one browser session (32 hex characters)."""
    return uuid.uuid4().hex


def set_analytics_id(value: str | None) -> None:
    """The id this session's backend calls and events carry."""
    _analytics_id.set(value)


def track_screen(name: str) -> None:
    """One "screen_viewed" event; failures are swallowed (a background queue)."""
    if _posthog is None:
        return
    try:
        _posthog.capture(
            "screen_viewed",
            distinct_id=_analytics_id.get() or "anonymous",
            properties={"screen": name},
        )
    except Exception:  # noqa: BLE001 - analytics never breaks the page
        pass


# The request never left this machine, so nothing changed on the backend.
NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.UnsupportedProtocol)

BACKEND_DOWN = (
    f"Can't reach the backend at {BACKEND_URL}. Start it, then reload this page."
)
MESSAGE_MAYBE_SAVED = (
    "Your message may have been saved. Reload the page to check before sending "
    "it again."
)
CHANGE_MAYBE_SAVED = (
    "Your change may have been saved. Reload the page to check before trying again."
)
READ_NO_ANSWER = "The backend took too long to answer. Reload the page to try again."
AI_UNAVAILABLE = "AI service is unavailable, try again in a minute."
AI_INVALID = "The coach's answer couldn't be used. Press Get feedback to try again."
# Shown at the top of every screen while live practice is paused: the AI
# model that plays the counterpart isn't running, so nothing new can start.
AI_UNAVAILABLE_NOTICE = (
    "Something went wrong, so live practice is paused for now. "
    "Please try again later — you can still look at your negotiations, "
    "past tries and saved feedback."
)
# A round or a fork needs the AI service: on a 503 or a 502 nothing was written.
ROUND_AI_UNAVAILABLE = (
    "The AI counterpart is unavailable, so your message was not sent. "
    "Try again in a minute."
)
ROUND_AI_INVALID = (
    "The AI counterpart's answer couldn't be used, so your message was not sent. "
    "Send it again."
)
FORK_AI_UNAVAILABLE = (
    "The AI counterpart is unavailable, so the new try was not created. "
    "Try again in a minute."
)
FORK_AI_INVALID = (
    "The AI counterpart's answer couldn't be used, so the new try was not "
    "created. Send it again."
)
SCENARIO_GONE = (
    "That negotiation no longer exists. Pick another one from My negotiations."
)
ATTEMPT_GONE = "That try no longer exists. Open the negotiation to see the others."
NOT_THE_API = (
    f"The service at {BACKEND_URL} did not answer like the negotiation backend. "
    "Check BACKEND_URL, then reload this page."
)
SCENARIO_LOCKED_EDIT = (
    "This negotiation already has tries, so its kind, difficulty and items "
    "can't change. Start a new one instead."
)
TOO_MANY_ARGUMENTS = (
    "A negotiation can have at most 10 arguments. Delete one to add another."
)
ARGUMENT_GONE = "That argument no longer exists. Reload the page."
SCENARIO_LOCKED_DELETE = (
    "This negotiation already has tries, so it can't be deleted. "
    "Delete its tries first."
)
ATTEMPT_HAS_FORKS = "Delete the tries branched from this one first."
TOO_MANY_PICTURES = "You can keep at most 12 pictures. Remove one to add another."
PICTURE_GONE = "That picture no longer exists. Reload the page."
MAX_DRAFT_BYTES = 20 * 1024  # the backend's limit for PUT /draft
RELOAD_FOR_STATE = "Reload the page to see the latest state."


# --- shapes (mirror the backend contract in CLAUDE.md) ---

Kind = Literal["JOB_TERMS", "PURCHASE", "FREELANCE", "OTHER"]
Difficulty = Literal["EASY", "MEDIUM", "HARD"]
Unit = Literal["CURRENCY", "DAYS", "HOURS", "PERCENT", "COUNT", "CUSTOM"]
Direction = Literal["MORE", "LESS"]
Status = Literal["ACTIVE", "DEAL", "NO_DEAL"]
Verdict = Literal["REACHED_TARGET", "MAXED_OUT", "LEFT_ON_TABLE", "NO_DEAL"]
Priority = Literal["LEAD", "BACKUP"]


class Item(TypedDict):
    id: int
    position: int
    name: str
    unit: Unit
    unit_label: str
    direction: Direction
    start_value: float
    target_value: float
    walk_away_value: float


class ItemIn(TypedDict):
    """An item as sent. A missing number is left out, so the backend says 422.
    `unit_label` is sent only for a CUSTOM unit."""

    name: str
    unit: Unit
    unit_label: NotRequired[str]
    direction: Direction
    start_value: NotRequired[float]
    target_value: NotRequired[float]
    walk_away_value: NotRequired[float]


class Scenario(TypedDict):
    id: int
    title: str
    kind: Kind
    kind_label: str
    counterpart: str
    context: str
    difficulty: Difficulty
    created_at: str
    meeting_at: str | None
    counterpart_role: str
    counterpart_traits: list[str]
    is_example: bool  # one of the examples added on first start
    items: list[Item]
    latest_active_attempt_id: NotRequired[int | None]


class ActiveAttemptLink(TypedDict):
    id: int
    scenario_id: int


class Argument(TypedDict):
    id: int
    scenario_id: int
    text: str
    priority: Priority
    position: int
    created_at: str


class BestValue(TypedDict):
    item_id: int
    value: float | None
    above_floor: bool | None


class Steps(TypedDict):
    date_set: bool
    arguments: bool
    practised: bool
    closed_above_floor: bool


class Summary(TypedDict):
    tries: int
    closed_tries: int
    argument_count: int
    best: list[BestValue]
    steps: Steps
    ready_steps: int


class Offer(TypedDict):
    item_id: int
    value: float
    above_floor: bool


class Round(TypedDict):
    id: int
    attempt_id: int
    number: int
    user_message: str
    counterpart_message: str | None
    counterpart_offer: list[Offer]
    reply_source: NotRequired[Literal["ai", "scripted"]]  # who wrote the reply
    # The backend's assessment of the argument (missing from an older backend).
    assessment: NotRequired[
        Literal["none", "skipped", "unavailable", "invalid", "assessed"]
    ]
    argument_strength: NotRequired[Literal["STRONG", "FAIR", "WEAK"] | None]
    argument_moved: NotRequired[bool]
    created_at: str


class HistoryResult(TypedDict):
    item_id: int
    name: str
    unit: Unit
    unit_label: str
    agreed: float | None
    above_floor: bool | None
    verdict: Verdict
    gap_to_limit: float | None


class Attempt(TypedDict):
    id: int
    scenario_id: int
    status: Status
    parent_attempt_id: int | None
    forked_at_round: int | None
    created_at: str
    closed_at: str | None
    rounds: list[Round]
    rounds_used: int
    max_rounds: int
    results: NotRequired[list[HistoryResult]]


class OutcomeRow(HistoryResult):
    direction: Direction
    start_value: float
    target_value: float
    walk_away_value: float
    hidden_limit: float
    target_was_reachable: bool


Tactic = Literal[
    "ANCHOR",
    "JUSTIFY",
    "QUESTION",
    "TRADE",
    "CONCEDE",
    "ALTERNATIVE",
    "ACCEPT",
    "OTHER",
]


class RoundNote(TypedDict):
    number: int
    tactic: Tactic
    note: str


class Feedback(TypedDict):
    attempt_id: int
    rounds: list[RoundNote]
    strengths: list[str]
    missed: list[str]
    next_try: str
    model: str
    created_at: str


class Labels(TypedDict):
    kind_labels: list[str]
    unit_labels: list[str]


class Profile(TypedDict):
    display_name: str
    avatar: str  # "preset-1" … "preset-8" or "image:<id>"
    updated_at: str


class ProfileImage(TypedDict):
    id: int
    created_at: str


# --- errors ---


class BackendError(Exception):
    """Any backend failure. str(error) is a message to show the user."""


class BackendUnavailable(BackendError):
    """Nothing reached the backend (refused, DNS, connect timeout)."""


class BackendNoAnswer(BackendError):
    """The request was sent but no reply came back: the outcome is unknown."""


class NotFound(BackendError):
    """404: the scenario or attempt is gone."""


class Conflict(BackendError):
    """409. `detail` is the backend's sentence; str() adds the next step."""

    def __init__(self, message: str, detail: str) -> None:
        super().__init__(message)
        self.detail = detail


class InvalidInput(BackendError):
    """422. `detail` is the backend's list; str() names each field in words.

    A form that skips blank item rows can call describe_422(error.detail,
    item_numbers=[...]) so "Item 2" means the row the user filled in.
    """

    def __init__(self, detail: list[dict[str, Any]]) -> None:
        super().__init__(describe_422(detail))
        self.detail = detail


FIELD_LABELS = {
    "title": "Title",
    "counterpart": "Who's on the other side?",
    "kind": "Kind",
    "difficulty": "Difficulty",
    "context": "Context",
    "items": "Items",
    "meeting_at": "Date",
    "counterpart_role": "Their role",
    "counterpart_traits": "Traits",
    "text": "Your argument",
    "priority": "Priority",
    "user_message": "Your message",
    "from_round": "Round",
    "outcome": "Outcome",
    "kind_label": "Kind",
    "display_name": "Display name",
    "avatar": "Picture",
    "file": "Add a picture",
}
ITEM_FIELD_LABELS = {
    "name": "name",
    "unit": "unit",
    "unit_label": "unit",
    "direction": "direction",
    "start_value": "now",
    "target_value": "target",
    "walk_away_value": "floor",
}


def _field_label(loc: Sequence[Any], item_numbers: Sequence[int] | None) -> str:
    parts = list(loc[1:]) if loc and loc[0] in ("body", "query", "path") else []
    if not parts:
        return "Form"
    if parts[0] == "items" and len(parts) > 1 and isinstance(parts[1], int):
        index = parts[1]
        if item_numbers is not None and index < len(item_numbers):
            number = item_numbers[index]
        else:
            number = index + 1
        if len(parts) == 2:
            return f"Item {number}"
        field = str(parts[2])
        return f"Item {number} {ITEM_FIELD_LABELS.get(field, field)}"
    return FIELD_LABELS.get(str(parts[0]), str(parts[0]))


def _sentence(text: str) -> str:
    text = text.strip().removeprefix("Value error, ")
    return text if text.endswith((".", "!", "?")) else f"{text}."


def describe_422(
    detail: Sequence[dict[str, Any]], item_numbers: Sequence[int] | None = None
) -> str:
    """One sentence per problem, naming the field by its form label.

    [{"loc": ["body", "items", 0, "target_value"], "msg": "Value error, x"}]
    -> "Item 1 target: x."
    """
    return " ".join(
        f"{_field_label(err.get('loc', []), item_numbers)}: "
        f"{_sentence(str(err.get('msg', 'is not valid')))}"
        for err in detail
    )


def check_sentence(error: dict[str, Any]) -> str:
    """What the coach says for one error from POST /items/check: the backend's
    own sentence for a whole-item problem, else the field's name first."""
    loc = [part for part in error.get("loc", []) if part != "body"]
    msg = _sentence(str(error.get("msg", "is not valid")))
    if not loc:
        return msg
    field = str(loc[-1])
    return f"Item {ITEM_FIELD_LABELS.get(field, field)}: {msg}"


Conflict409 = str | Callable[[str], str] | None


def _not_found(detail: Any) -> str:
    if isinstance(detail, str) and detail.startswith("Attempt"):
        return ATTEMPT_GONE
    if isinstance(detail, str) and detail.startswith("Argument"):
        return ARGUMENT_GONE
    if isinstance(detail, str) and detail.startswith("Picture"):
        return PICTURE_GONE
    return SCENARIO_GONE


def _error_for(response: httpx.Response, conflict: Conflict409) -> BackendError:
    code = response.status_code
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if code == 422 and isinstance(detail, list):
        try:
            return InvalidInput(detail)
        except (AttributeError, TypeError):
            pass  # not the backend's shape; fall through to the generic text
    if code == 422 and isinstance(detail, str):
        # A non-list detail is the backend's own sentence: keep it, instead
        # of the generic HTTP-422 sentence.
        return BackendError(_with_next_step(detail, "Reload the page and try again."))
    if code == 404:
        return NotFound(_not_found(detail))
    if code == 409:
        text = detail if isinstance(detail, str) else ""
        if callable(conflict):
            return Conflict(conflict(text), text)
        if conflict:
            return Conflict(conflict, text)
        return Conflict(_with_next_step(text, RELOAD_FOR_STATE), text)
    return BackendError(
        f"Something went wrong (HTTP {code}). Reload the page and try again."
    )


def _with_next_step(detail: str, step: str) -> str:
    return f"{_sentence(detail)} {step}" if detail else step


class _DemoWrites:
    """Bound work triggered inside an already-open Streamlit WebSocket.

    Each demo login has one frontend process. Its tabs share the same budget.
    Keep the lock only while updating timestamps, never across a network call.
    """

    def __init__(self):
        self.lock = Lock()
        self.writes: deque[float] = deque()
        self.runs: deque[float] = deque()

    def admit(self, path: str) -> None:
        needs_model = path.endswith(("/rounds", "/fork", "/feedback"))
        with self.lock:
            now = monotonic()
            for events in (self.writes, self.runs):
                while events and events[0] <= now - 60:
                    events.popleft()
            if len(self.writes) >= 90 or (needs_model and len(self.runs) >= 30):
                raise BackendError(
                    "This demo account is busy. Nothing was sent. "
                    "Wait a minute and try again."
                )
            self.writes.append(now)
            if needs_model:
                self.runs.append(now)


_demo_writes = _DemoWrites()


def _request(
    method: str,
    path: str,
    *,
    conflict: Conflict409 = None,
    sends_message: bool = False,
    statuses: dict[int, str] | None = None,
    **kwargs: Any,
) -> httpx.Response:
    """Send one request. `conflict` is the caller's sentence (or a function of
    the backend's detail) for a 409. `sends_message` picks the lost-reply text.
    `statuses` gives the caller's sentence for other error statuses.
    """
    if DEMO_MODE and method in ("POST", "PATCH", "PUT", "DELETE"):
        _demo_writes.admit(path)
    kwargs.setdefault("timeout", TIMEOUT)
    if session := _analytics_id.get():
        kwargs["headers"] = {**kwargs.get("headers", {}), ANALYTICS_HEADER: session}
    try:
        response = _backend_client.request(method, f"{BACKEND_URL}{path}", **kwargs)
    except NOT_SENT as exc:  # must come first: these are TransportErrors too
        raise BackendUnavailable(BACKEND_DOWN) from exc
    except httpx.TransportError as exc:  # sent, but no full reply
        if method == "GET":
            raise BackendNoAnswer(READ_NO_ANSWER) from exc
        raise BackendNoAnswer(
            MESSAGE_MAYBE_SAVED if sends_message else CHANGE_MAYBE_SAVED
        ) from exc
    if response.is_error:
        if statuses and response.status_code in statuses:
            raise BackendError(statuses[response.status_code])
        raise _error_for(response, conflict)
    return response


def _json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError as exc:
        raise BackendError(NOT_THE_API) from exc


def _all_pages(path: str, params: dict[str, Any] | None = None) -> list[Any]:
    """Read a list page by page, so nothing past the first 100 is cut off."""
    rows: list[Any] = []
    offset = 0
    while True:
        page = _json(
            _request(
                "GET",
                path,
                params={**(params or {}), "offset": offset, "limit": PAGE_SIZE},
            )
        )
        if not isinstance(page, list):
            raise BackendError(NOT_THE_API)
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        offset += PAGE_SIZE


# --- health ---


def health() -> dict:
    """The backend's /health body. Raises BackendUnavailable when the backend
    can't be reached."""
    return _json(_request("GET", "/health"))


def ai_available(health: dict | None) -> bool:
    """True when live practice is possible. A backend that predates the
    `ai_service` field in /health is treated as available, so an older
    backend keeps working."""
    if not health:
        return True
    ai_service = health.get("ai_service")
    if not isinstance(ai_service, dict):
        return True
    return bool(ai_service.get("available"))


# --- scenarios ---


def list_scenarios() -> list[Scenario]:
    return _all_pages("/scenarios")


def overview_data() -> tuple[list[Scenario], dict[int, Summary]]:
    """Read overview data in pages, supporting servers predating include_summary."""
    rows = _all_pages("/scenarios", {"include_summary": True})
    summaries = {}
    for row in rows:
        summary = row.pop("summary", None)
        sid = row["id"]
        summaries[sid] = get_summary(sid) if summary is None else summary
    return rows, summaries


def latest_active_attempt(scenarios: Sequence[Scenario]) -> ActiveAttemptLink | None:
    """Find the last open try without downloading every conversation."""
    if all("latest_active_attempt_id" in scenario for scenario in scenarios):
        links = [
            ActiveAttemptLink(id=aid, scenario_id=scenario["id"])
            for scenario in scenarios
            if (aid := scenario["latest_active_attempt_id"]) is not None
        ]
    else:
        # An earlier backend ignores include_summary.
        ids = {scenario["id"] for scenario in scenarios}
        links = [
            ActiveAttemptLink(id=a["id"], scenario_id=a["scenario_id"])
            for a in list_attempts()
            if a["status"] == "ACTIVE" and a["scenario_id"] in ids
        ]
    return max(links, key=lambda link: link["id"], default=None)


def get_scenario(scenario_id: int) -> Scenario:
    return _json(_request("GET", f"/scenarios/{scenario_id}"))


def create_scenario(
    *,
    title: str,
    counterpart: str,
    kind: Kind,
    items: Sequence[ItemIn],
    difficulty: Difficulty | None = None,
    meeting_at: str | None = None,
    kind_label: str = "",
    context: str = "",
    counterpart_role: str = "",
    counterpart_traits: list[str] | None = None,
) -> Scenario:
    """POST the set-up's answers. `difficulty` is sent only when given (the
    backend's default is MEDIUM); the review card sends the difficulty the
    user picked there. `meeting_at` only when there is one, `kind_label`
    only for OTHER, `context` only when the set-up copied it from an
    example. `counterpart_role` and `counterpart_traits` only when the
    set-up copied them from an example (round 5: they used to be dropped,
    so a picked example lost its role, its traits and its difficulty)."""
    body: dict[str, Any] = {
        "title": title,
        "kind": kind,
        "counterpart": counterpart,
        "items": [dict(item) for item in items],
    }
    if difficulty is not None:
        body["difficulty"] = difficulty
    if kind == "OTHER":
        body["kind_label"] = kind_label
    if meeting_at is not None:
        body["meeting_at"] = meeting_at
    if context:
        body["context"] = context
    if counterpart_role:
        body["counterpart_role"] = counterpart_role
    if counterpart_traits:
        body["counterpart_traits"] = list(counterpart_traits)
    return _json(_request("POST", "/scenarios", json=body))


SCENARIO_FIELDS = frozenset(
    {
        "title",
        "counterpart",
        "kind",
        "kind_label",
        "difficulty",
        "context",
        "items",
        "meeting_at",
        "counterpart_role",
        "counterpart_traits",
    }
)


def update_scenario(scenario_id: int, changes: dict[str, Any]) -> Scenario:
    """PATCH only the fields given. `items`, if given, replaces the whole list."""
    unknown = set(changes) - SCENARIO_FIELDS
    if unknown:
        raise ValueError(f"not scenario fields: {sorted(unknown)}")
    return _json(
        _request(
            "PATCH",
            f"/scenarios/{scenario_id}",
            json=changes,
            conflict=SCENARIO_LOCKED_EDIT,
        )
    )


def delete_scenario(scenario_id: int, include_attempts: bool = False) -> None:
    _request(
        "DELETE",
        f"/scenarios/{scenario_id}",
        params={"include_attempts": "true"} if include_attempts else None,
        conflict=SCENARIO_LOCKED_DELETE,
    )


def copy_scenario(scenario_id: int, difficulty: Difficulty) -> Scenario:
    """POST /scenarios/{id}/copy: the same negotiation at another level, with
    no tries. The backend names it "<title> (<Level>)"."""
    return _json(
        _request(
            "POST",
            f"/scenarios/{scenario_id}/copy",
            json={"difficulty": difficulty},
        )
    )


def get_summary(scenario_id: int) -> Summary:
    """Preparation steps, counts and best values, all computed by the backend."""
    return _json(_request("GET", f"/scenarios/{scenario_id}/summary"))


def get_labels() -> Labels:
    """The kind and unit labels already in use, for the set-up's pills."""
    return _json(_request("GET", "/labels"))


def save_label(kind: Literal["kind", "unit"], text: str) -> dict[str, Any]:
    """POST /labels: keep a confirmed label for next time. Saving one that
    exists (ignoring case) is fine: the backend answers with the existing row."""
    return _json(_request("POST", "/labels", json={"kind": kind, "text": text}))


def check_item(item: ItemIn) -> None:
    """POST /items/check. Raises InvalidInput with the backend's sentences."""
    _request("POST", "/items/check", json=dict(item))


def closest_label(typed: str, candidates: Iterable[str]) -> str | None:
    """The candidate a typed label probably meant: the closest one with a
    difflib ratio of at least 0.8, ignoring case. None when nothing is that
    close, or when one of them is the typed text itself (ignoring case)."""
    key = typed.strip().casefold()
    best, best_ratio = None, 0.0
    for candidate in candidates:
        other = candidate.casefold()
        if other == key:
            return None
        ratio = difflib.SequenceMatcher(None, key, other).ratio()
        if ratio >= 0.8 and ratio > best_ratio:
            best, best_ratio = candidate, ratio
    return best


# --- arguments ---


def list_arguments(scenario_id: int) -> list[Argument]:
    """In the backend's order: LEAD first, then by position."""
    return _json(_request("GET", f"/scenarios/{scenario_id}/arguments"))


def create_argument(scenario_id: int, text: str, priority: Priority) -> Argument:
    return _json(
        _request(
            "POST",
            f"/scenarios/{scenario_id}/arguments",
            json={"text": text, "priority": priority},
            conflict=TOO_MANY_ARGUMENTS,
        )
    )


def update_argument(argument_id: int, changes: dict[str, Any]) -> Argument:
    """PATCH only the fields given: `text` and/or `priority`."""
    unknown = set(changes) - {"text", "priority"}
    if unknown:
        raise ValueError(f"not argument fields: {sorted(unknown)}")
    return _json(_request("PATCH", f"/arguments/{argument_id}", json=changes))


def delete_argument(argument_id: int) -> None:
    _request("DELETE", f"/arguments/{argument_id}")  # 204, no body to parse


# --- attempts ("tries" in the UI) ---


def list_attempts(scenario_id: int | None = None) -> list[Attempt]:
    """Attempts in creation order, optionally limited to one scenario."""
    params = {"scenario_id": scenario_id} if scenario_id is not None else None
    return _all_pages("/attempts", params)


def attempt_history(scenario_id: int) -> list[Attempt]:
    """Fetch the conversation tree and compact results together."""
    return _all_pages(
        "/attempts", {"scenario_id": scenario_id, "include_results": True}
    )


def history_results(attempt: Attempt) -> Sequence[HistoryResult]:
    """Only closed tries include results. Older servers require a separate read."""
    if attempt["status"] == "ACTIVE":
        return []
    if "results" in attempt:
        return attempt["results"]
    return get_outcome(attempt["id"])


def create_attempt(scenario_id: int) -> Attempt:
    return _json(_request("POST", f"/scenarios/{scenario_id}/attempts"))


def get_attempt(attempt_id: int) -> Attempt:
    return _json(_request("GET", f"/attempts/{attempt_id}"))


def delete_attempt(attempt_id: int) -> None:
    _request(  # 204, no body to parse
        "DELETE", f"/attempts/{attempt_id}", conflict=ATTEMPT_HAS_FORKS
    )


def send_round(attempt_id: int, user_message: str) -> Round:
    """POST exactly {"user_message": ...}; the reply holds the counterpart's.
    A 503 or a 502 (the AI service failed) wrote nothing: own words for each."""
    return _json(
        _request(
            "POST",
            f"/attempts/{attempt_id}/rounds",
            json={"user_message": user_message},
            sends_message=True,
            statuses={503: ROUND_AI_UNAVAILABLE, 502: ROUND_AI_INVALID},
            timeout=ROUND_TIMEOUT,
        )
    )


def fork_attempt(attempt_id: int, from_round: int, user_message: str) -> Attempt:
    """A 503 or a 502 (the AI service failed) created nothing."""
    return _json(
        _request(
            "POST",
            f"/attempts/{attempt_id}/fork",
            json={"from_round": from_round, "user_message": user_message},
            sends_message=True,
            statuses={503: FORK_AI_UNAVAILABLE, 502: FORK_AI_INVALID},
            timeout=ROUND_TIMEOUT,
        )
    )


def assessment(rnd: Round) -> str | None:
    """What the backend says happened when it rated the round's argument, or
    None (an older backend didn't say)."""
    return rnd.get("assessment")


def argument_strength(rnd: Round) -> str | None:
    """The round's assessment, or None (not assessed, or an older backend)."""
    return rnd.get("argument_strength")


def argument_moved(rnd: Round) -> bool:
    """Whether the backend says this round's argument moved them (False if an
    older backend didn't say)."""
    return bool(rnd.get("argument_moved", False))


def moved_count(attempt: Attempt) -> tuple[int, int]:
    """(assessed rounds the backend marked moved, rounds it assessed). Counts
    the backend's fields; it never decides whether a round moved them."""
    rated = [r for r in attempt["rounds"] if assessment(r) == "assessed"]
    return sum(argument_moved(r) for r in rated), len(rated)


def get_feedback(attempt_id: int) -> Feedback | None:
    """The coach's feedback on a closed try, or None when there is none yet."""
    try:
        return _json(_request("GET", f"/attempts/{attempt_id}/feedback"))
    except NotFound:
        return None


def request_feedback(attempt_id: int) -> Feedback:
    """POST (no body): the backend asks the AI service and stores the answer.
    503 and 502 get their own words; a 409 is the backend's sentence."""
    return _json(
        _request(
            "POST",
            f"/attempts/{attempt_id}/feedback",
            conflict=lambda detail: _sentence(detail) if detail else "",
            statuses={503: AI_UNAVAILABLE, 502: AI_INVALID},
            timeout=FEEDBACK_TIMEOUT,
        )
    )


def _close_next_step(detail: str) -> str:
    if detail.startswith("There is no offer on the table yet"):
        return _with_next_step(detail, "Send a message first.")
    if detail.startswith("The counterpart would not agree"):
        return _with_next_step(detail, "Send another message and try again.")
    if "already closed" in detail:
        return _with_next_step(detail, "Reload the page to see how it went.")
    return _with_next_step(detail, RELOAD_FOR_STATE)


def close_attempt(attempt_id: int, outcome: Literal["DEAL", "NO_DEAL"]) -> Attempt:
    """DEAL accepts the counterpart's latest offer; NO_DEAL walks away."""
    return _json(
        _request(
            "POST",
            f"/attempts/{attempt_id}/close",
            json={"outcome": outcome},
            conflict=_close_next_step,
        )
    )


def get_outcome(attempt_id: int) -> list[OutcomeRow]:
    """Only for a closed attempt; the backend answers 409 while it is ACTIVE."""
    return _json(_request("GET", f"/attempts/{attempt_id}/outcome"))


# --- the profile (one user until accounts exist) ---

PROFILE_FIELDS = frozenset({"display_name", "avatar"})


def get_profile() -> Profile:
    return _json(_request("GET", "/profile"))


def update_profile(changes: dict[str, Any]) -> Profile:
    """PATCH only the fields given: `display_name` and/or `avatar`."""
    unknown = set(changes) - PROFILE_FIELDS
    if unknown:
        raise ValueError(f"not profile fields: {sorted(unknown)}")
    return _json(_request("PATCH", "/profile", json=changes))


IMAGE_AVATAR = "image:"  # the profile's avatar for an uploaded picture


def image_avatar(image_id: int) -> str:
    """The avatar id of an uploaded picture: 5 -> "image:5"."""
    return f"{IMAGE_AVATAR}{image_id}"


def image_id_of(avatar: str) -> int | None:
    """ "image:5" -> 5; a preset (or anything else) -> None."""
    number = avatar.removeprefix(IMAGE_AVATAR)
    if avatar.startswith(IMAGE_AVATAR) and number.isascii() and number.isdigit():
        return int(number)
    return None


def list_profile_images() -> list[ProfileImage]:
    """The uploaded pictures, by id (at most 12, so one page)."""
    return _json(_request("GET", "/profile/images"))


def add_profile_image(filename: str, data: bytes, content_type: str) -> ProfileImage:
    """POST the picture (multipart field `file`); the backend checks size and
    type, and refuses a 13th. It does not become the avatar by itself."""
    files = {"file": (filename, data, content_type)}
    return _json(
        _request("POST", "/profile/images", files=files, conflict=TOO_MANY_PICTURES)
    )


def get_profile_image(image_id: int) -> bytes | None:
    """A picture's bytes, or None if it is gone (404) or can't be read.

    The backend checks only the first bytes, so a damaged file can get through;
    shown as an avatar it would raise in the page instead of falling back.
    """
    try:
        data = _request("GET", f"/profile/images/{image_id}").content
    except NotFound:
        return None
    try:
        with Image.open(BytesIO(data)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        return None
    return data


def delete_profile_image(image_id: int) -> None:
    """DELETE /profile/images/{id}. If it was the avatar, the backend picks
    the first preset."""
    _request("DELETE", f"/profile/images/{image_id}")  # 204, no body to parse


# --- the set-up's draft (one, until accounts exist) ---


def get_draft() -> dict[str, Any] | None:
    """The saved set-up state, or None when there is no draft (404)."""
    try:
        draft = _json(_request("GET", "/draft"))
    except NotFound:
        return None
    state = draft.get("state") if isinstance(draft, dict) else None
    return state if isinstance(state, dict) else None


def save_draft(state: dict[str, Any]) -> None:
    """PUT exactly {"state": ...}; the whole draft is replaced."""
    _request("PUT", "/draft", json={"state": state})


def delete_draft() -> None:
    """DELETE /draft. Having no draft (404) is fine: there is nothing left."""
    try:
        _request("DELETE", "/draft")
    except NotFound:
        pass


def draft_size(state: dict[str, Any]) -> int:
    """Bytes of the state as the backend counts them: compact UTF-8 JSON."""
    return len(json.dumps(state, separators=(",", ":"), ensure_ascii=False).encode())


def fit_draft(state: dict[str, Any], trim: str = "history") -> dict | None:
    """The state with the oldest entries of `state[trim]` left out until it
    fits MAX_DRAFT_BYTES, or None when it doesn't fit even without them."""
    fitted = dict(state)
    entries = list(fitted.get(trim) or [])
    while True:
        fitted[trim] = entries
        if draft_size(fitted) <= MAX_DRAFT_BYTES:
            return fitted
        if not entries:
            return None
        entries = entries[1:]


# --- avatars: bundled images and initials (never HTML in the page) ---

STATIC = "/app/static/avatars"  # served by Streamlit's static file serving
COACH_AVATAR = f"{STATIC}/coach.png"
LAVENDER, PEACH, INK = "#EDE8F5", "#F6E3D6", "#2A2540"
LEADING_WORDS = frozenset({"the", "my", "a", "an", "our", "your"})


def initials(text: str, letters: int = 2) -> str:
    """Up to `letters` first letters of the words, leaving out a leading
    article: "the client" -> "C", "Dana Levi" -> "DL", "" -> "?"."""
    words = [w for w in text.split() if any(c.isalnum() for c in w)]
    if len(words) > 1 and words[0].casefold() in LEADING_WORDS:
        words = words[1:]
    found = [next(c for c in w if c.isalnum()).upper() for w in words[:letters]]
    return "".join(found) or "?"


def initials_avatar(text: str, background: str, letters: int = 2) -> str:
    """A round SVG avatar with the initials, escaped. st.chat_message turns
    an SVG string into an image, so the text never becomes page HTML."""
    shown = escape(initials(text, letters))
    size = 34 if len(shown) == 1 else 28
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80" '
        'viewBox="0 0 80 80">'
        f'<circle cx="40" cy="40" r="40" fill="{background}"/>'
        f'<text x="40" y="41" text-anchor="middle" dominant-baseline="central" '
        f'font-family="Inter, Helvetica, Arial, sans-serif" font-size="{size}" '
        f'font-weight="600" fill="{INK}">{shown}</text></svg>'
    )


def counterpart_avatar(counterpart: str) -> str:
    return initials_avatar(counterpart, PEACH)


def default_avatar(display_name: str) -> str:
    return initials_avatar(display_name, LAVENDER, letters=1)


def image_uri(image: bytes | str) -> str:
    """An avatar for a Markdown image (a pill or popover label): a static path
    stays as it is; image bytes and SVG text become a data: URI."""
    if isinstance(image, str) and not image.lstrip().startswith("<svg"):
        return image
    if isinstance(image, str):
        data, media_type = image.encode(), "image/svg+xml"
    else:
        data = image
        media_type = "image/png" if image.startswith(b"\x89PNG") else "image/jpeg"
    return f"data:{media_type};base64,{base64.b64encode(data).decode()}"


# --- dates and times ---
# streamlit_app.py may import only streamlit, api and string, so the few
# date helpers it needs live here. All times from the backend are UTC.


def zone(name: str | None) -> ZoneInfo:
    """The viewer's time zone (from st.context.timezone), UTC if unknown."""
    try:
        return ZoneInfo(name) if name else ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def now(zone_name: str | None) -> datetime:
    return datetime.now(UTC).astimezone(zone(zone_name))


def local_time(iso: str, zone_name: str | None) -> datetime:
    """A backend time ("2026-12-03T09:00:00Z") in the viewer's zone."""
    value = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(zone(zone_name))


def days_until(iso: str, zone_name: str | None) -> int:
    """Calendar days from today to the meeting, in the viewer's zone."""
    return (local_time(iso, zone_name).date() - now(zone_name).date()).days


def is_future(iso: str, zone_name: str | None) -> bool:
    return local_time(iso, zone_name) > now(zone_name)


def to_utc_iso(day: date, at: time, zone_name: str | None) -> str:
    """A date and time picked in the viewer's zone, as UTC for the backend."""
    local = datetime.combine(day, at, tzinfo=zone(zone_name))
    return local.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
