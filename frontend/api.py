"""HTTP calls to the negotiation backend. The only module that uses httpx.

One function per backend call the UI contract in CLAUDE.md uses. Every failure
leaves this module as a BackendError whose str() is a sentence the page can
show as is: words plus a next step ("States and errors" in the UI contract).
There are no retries.
"""

import difflib
import os
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, date, datetime, time
from html import escape
from io import BytesIO
from typing import Any, Literal, NotRequired, TypedDict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from PIL import Image, UnidentifiedImageError

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
TIMEOUT = httpx.Timeout(10.0, connect=2.0)
PAGE_SIZE = 100  # the backend's largest `limit`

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
SCENARIO_GONE = "That negotiation no longer exists. Pick another one from the sidebar."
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
    created_at: str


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


class OutcomeRow(TypedDict):
    item_id: int
    name: str
    unit: Unit
    unit_label: str
    direction: Direction
    start_value: float
    target_value: float
    walk_away_value: float
    agreed: float | None
    above_floor: bool | None
    hidden_limit: float
    verdict: Verdict
    gap_to_limit: float | None
    target_was_reachable: bool


class Labels(TypedDict):
    kind_labels: list[str]
    unit_labels: list[str]


class Profile(TypedDict):
    display_name: str
    avatar: str  # "preset-1" … "preset-8" or "upload"
    has_avatar_image: bool
    updated_at: str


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
    "file": "Upload your own",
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


def _request(
    method: str,
    path: str,
    *,
    conflict: Conflict409 = None,
    sends_message: bool = False,
    **kwargs: Any,
) -> httpx.Response:
    """Send one request. `conflict` is the caller's sentence (or a function of
    the backend's detail) for a 409. `sends_message` picks the lost-reply text.
    """
    kwargs.setdefault("timeout", TIMEOUT)
    try:
        response = httpx.request(method, f"{BACKEND_URL}{path}", **kwargs)
    except NOT_SENT as exc:  # must come first: these are TransportErrors too
        raise BackendUnavailable(BACKEND_DOWN) from exc
    except httpx.TransportError as exc:  # sent, but no full reply
        if method == "GET":
            raise BackendNoAnswer(READ_NO_ANSWER) from exc
        raise BackendNoAnswer(
            MESSAGE_MAYBE_SAVED if sends_message else CHANGE_MAYBE_SAVED
        ) from exc
    if response.is_error:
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


def health() -> None:
    """Raises BackendUnavailable when the backend can't be reached."""
    _request("GET", "/health")


# --- scenarios ---


def list_scenarios() -> list[Scenario]:
    return _all_pages("/scenarios")


def get_scenario(scenario_id: int) -> Scenario:
    return _json(_request("GET", f"/scenarios/{scenario_id}"))


def create_scenario(
    *,
    title: str,
    counterpart: str,
    kind: Kind,
    difficulty: Difficulty,
    items: Sequence[ItemIn],
    meeting_at: str | None = None,
    kind_label: str = "",
) -> Scenario:
    """POST the set-up's answers. `meeting_at` is sent only when there is one,
    `kind_label` only for OTHER."""
    body: dict[str, Any] = {
        "title": title,
        "kind": kind,
        "counterpart": counterpart,
        "difficulty": difficulty,
        "items": [dict(item) for item in items],
    }
    if kind == "OTHER":
        body["kind_label"] = kind_label
    if meeting_at is not None:
        body["meeting_at"] = meeting_at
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


def delete_scenario(scenario_id: int) -> None:
    _request(  # 204, no body to parse
        "DELETE", f"/scenarios/{scenario_id}", conflict=SCENARIO_LOCKED_DELETE
    )


def get_summary(scenario_id: int) -> Summary:
    """Preparation steps, counts and best values, all computed by the backend."""
    return _json(_request("GET", f"/scenarios/{scenario_id}/summary"))


def get_labels() -> Labels:
    """The kind and unit labels already in use, for the set-up's pills."""
    return _json(_request("GET", "/labels"))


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


def list_attempts(scenario_id: int) -> list[Attempt]:
    """The scenario's attempts ordered by id, which is creation order."""
    return _all_pages("/attempts", {"scenario_id": scenario_id})


def create_attempt(scenario_id: int) -> Attempt:
    return _json(_request("POST", f"/scenarios/{scenario_id}/attempts"))


def get_attempt(attempt_id: int) -> Attempt:
    return _json(_request("GET", f"/attempts/{attempt_id}"))


def delete_attempt(attempt_id: int) -> None:
    _request(  # 204, no body to parse
        "DELETE", f"/attempts/{attempt_id}", conflict=ATTEMPT_HAS_FORKS
    )


def send_round(attempt_id: int, user_message: str) -> Round:
    """POST exactly {"user_message": ...}; the reply holds the counterpart's."""
    return _json(
        _request(
            "POST",
            f"/attempts/{attempt_id}/rounds",
            json={"user_message": user_message},
            sends_message=True,
        )
    )


def fork_attempt(attempt_id: int, from_round: int, user_message: str) -> Attempt:
    return _json(
        _request(
            "POST",
            f"/attempts/{attempt_id}/fork",
            json={"from_round": from_round, "user_message": user_message},
            sends_message=True,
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


def upload_avatar(filename: str, data: bytes, content_type: str) -> Profile:
    """PUT the image (multipart field `file`); the backend checks size and type."""
    files = {"file": (filename, data, content_type)}
    return _json(_request("PUT", "/profile/avatar", files=files))


def get_avatar_image() -> bytes | None:
    """The uploaded image, or None if there is none (404) or it can't be read.

    The backend checks only the first bytes, so a damaged file can get through;
    shown as an avatar it would raise in the page instead of falling back.
    """
    try:
        data = _request("GET", "/profile/avatar").content
    except NotFound:
        return None
    try:
        with Image.open(BytesIO(data)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        return None
    return data


# --- avatars: bundled images and initials (never HTML in the page) ---

STATIC = "/app/static/avatars"  # served by Streamlit's static file serving
COACH_AVATAR = f"{STATIC}/coach.png"
AVATAR_PRESETS = {
    "preset-1": "Circle",
    "preset-2": "Triangle",
    "preset-3": "Square",
    "preset-4": "Diamond",
    "preset-5": "Half moon",
    "preset-6": "Arch",
    "preset-7": "Three dots",
    "preset-8": "Plus",
}
LAVENDER, PEACH, INK = "#EDE8F5", "#F6E3D6", "#2A2540"
LEADING_WORDS = frozenset({"the", "my", "a", "an", "our", "your"})


def preset_url(preset: str) -> str:
    return f"{STATIC}/{preset}.png"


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
