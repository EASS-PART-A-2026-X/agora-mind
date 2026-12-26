"""A fake backend (respx) that serves reads from in-memory data, plus helpers
to drive the page in-process (AppTest).

Names, keys and sentences in the tests come from the UI contract in CLAUDE.md.
"""

import json
import re
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from streamlit.testing.v1 import AppTest

from api import BACKEND_URL as BASE  # the URL api.py really calls

APP = "../streamlit_app.py"  # resolved relative to the test file
CREATED = "2026-11-20T10:00:00Z"


# --- data builders (shapes from the backend contract) ---


def item(
    item_id: int,
    position: int,
    name: str,
    unit: str = "CURRENCY",
    direction: str = "MORE",
    start: float = 100.0,
    target: float = 200.0,
    floor: float = 150.0,
) -> dict:
    return {
        "id": item_id,
        "position": position,
        "name": name,
        "unit": unit,
        "unit_label": "",
        "direction": direction,
        "start_value": start,
        "target_value": target,
        "walk_away_value": floor,
    }


SALARY = item(9, 1, "Monthly salary", "CURRENCY", "MORE", 18000.0, 21000.0, 19000.0)
VACATION = item(10, 2, "Vacation days", "DAYS", "MORE", 12.0, 18.0, 14.0)
ITEM_NAMES = [SALARY["name"], VACATION["name"]]

SCENARIO = {
    "id": 4,
    "title": "Salary review",
    "kind": "JOB_TERMS",
    "kind_label": "",
    "counterpart": "my manager",
    "context": "",
    "difficulty": "MEDIUM",
    "created_at": CREATED,
    "meeting_at": None,
    "counterpart_role": "Team lead",
    "counterpart_traits": ["Budget-minded"],
    "is_example": False,
    "items": [SALARY, VACATION],
}


def summary(**overrides: Any) -> dict:
    """A summary as the backend computes it; tests pass the values they need."""
    steps = {
        "date_set": False,
        "arguments": False,
        "practised": False,
        "closed_above_floor": False,
    } | overrides.pop("steps", {})
    body = {
        "tries": 0,
        "closed_tries": 0,
        "argument_count": 0,
        "best": [
            {"item_id": SALARY["id"], "value": None, "above_floor": None},
            {"item_id": VACATION["id"], "value": None, "above_floor": None},
        ],
        "steps": steps,
        "ready_steps": sum(steps.values()),
    }
    return body | overrides


def argument(argument_id: int, text: str, priority: str = "BACKUP", position=1):
    return {
        "id": argument_id,
        "scenario_id": SCENARIO["id"],
        "text": text,
        "priority": priority,
        "position": position,
        "created_at": CREATED,
    }


def round_(
    round_id: int,
    attempt_id: int,
    number: int,
    user_message: str,
    offers: tuple[float, float] = (18000.0, 12.0),
) -> dict:
    return {
        "id": round_id,
        "attempt_id": attempt_id,
        "number": number,
        "user_message": user_message,
        "counterpart_message": f"Reply {number}.",
        "counterpart_offer": [
            {
                "item_id": SALARY["id"],
                "value": offers[0],
                "above_floor": offers[0] >= SALARY["walk_away_value"],
            },
            {
                "item_id": VACATION["id"],
                "value": offers[1],
                "above_floor": offers[1] >= VACATION["walk_away_value"],
            },
        ],
        "created_at": CREATED,
    }


def attempt(
    attempt_id: int,
    rounds: list[dict],
    status: str = "ACTIVE",
    parent: int | None = None,
    forked_at: int | None = None,
    scenario_id: int = 4,
    max_rounds: int = 5,  # MEDIUM, the SCENARIO fixture's difficulty (note 8)
) -> dict:
    return {
        "id": attempt_id,
        "scenario_id": scenario_id,
        "status": status,
        "parent_attempt_id": parent,
        "forked_at_round": forked_at,
        "created_at": CREATED,
        "closed_at": None if status == "ACTIVE" else CREATED,
        "rounds": rounds,
        "rounds_used": len(rounds),
        "max_rounds": max_rounds,
    }


def outcome_row(source: dict, agreed: float | None, limit: float, verdict: str):
    gap = None if agreed is None else abs(limit - agreed)
    if verdict in ("REACHED_TARGET", "MAXED_OUT"):
        gap = 0.0
    return {
        "item_id": source["id"],
        "name": source["name"],
        "unit": source["unit"],
        "unit_label": source["unit_label"],
        "direction": source["direction"],
        "start_value": source["start_value"],
        "target_value": source["target_value"],
        "walk_away_value": source["walk_away_value"],
        "agreed": agreed,
        "above_floor": None if agreed is None else agreed >= source["walk_away_value"],
        "hidden_limit": limit,
        "verdict": verdict,
        "gap_to_limit": gap,
        "target_was_reachable": limit >= source["target_value"],
    }


PROFILE = {
    "display_name": "You",
    "avatar": "preset-1",
    "updated_at": CREATED,
}


# --- the fake backend ---


class FakeBackend:
    """Serves every GET the page makes from these lists and dicts.

    Tests add their own routes for writes (POST, PATCH, DELETE) on `mock`.
    """

    def __init__(self, mock: respx.MockRouter) -> None:
        self.mock = mock
        self.scenarios: list[dict] = []
        self.attempts: list[dict] = []
        self.outcomes: dict[int, list[dict]] = {}
        self.summaries: dict[int, dict] = {}
        self.arguments: dict[int, list[dict]] = {}
        self.labels: dict = {"kind_labels": [], "unit_labels": []}
        self.profile: dict = dict(PROFILE)
        self.images: dict[int, bytes] = {}  # uploaded pictures by id
        self.draft: dict | None = None  # the set-up's state, as last PUT
        self.feedback: dict[int, dict] = {}  # coach feedback by attempt id

        self.health = mock.get("/health").respond(200, json={"status": "ok"})
        self.list_scenarios = mock.get("/scenarios").mock(side_effect=self._scenarios)
        self.get_scenario = mock.get(path__regex=r"^/scenarios/(?P<sid>\d+)$").mock(
            side_effect=self._scenario
        )
        self.get_summary = mock.get(
            path__regex=r"^/scenarios/(?P<sid>\d+)/summary$"
        ).mock(side_effect=self._summary)
        self.list_arguments = mock.get(
            path__regex=r"^/scenarios/(?P<sid>\d+)/arguments$"
        ).mock(side_effect=self._arguments)
        self.list_attempts = mock.get("/attempts").mock(side_effect=self._attempts)
        self.get_attempt = mock.get(path__regex=r"^/attempts/(?P<aid>\d+)$").mock(
            side_effect=self._attempt
        )
        self.get_outcome = mock.get(
            path__regex=r"^/attempts/(?P<aid>\d+)/outcome$"
        ).mock(side_effect=self._outcome)
        self.get_feedback = mock.get(
            path__regex=r"^/attempts/(?P<aid>\d+)/feedback$"
        ).mock(side_effect=self._feedback)
        self.get_labels = mock.get("/labels").mock(
            side_effect=lambda request: httpx.Response(200, json=self.labels)
        )
        self.get_profile = mock.get("/profile").mock(
            side_effect=lambda request: httpx.Response(200, json=self.profile)
        )
        self.list_images = mock.get("/profile/images").mock(
            side_effect=lambda request: httpx.Response(
                200,
                json=[{"id": i, "created_at": CREATED} for i in sorted(self.images)],
            )
        )
        self.get_image = mock.get(path__regex=r"^/profile/images/(?P<iid>\d+)$").mock(
            side_effect=self._image
        )
        self.delete_image = mock.delete(
            path__regex=r"^/profile/images/(?P<iid>\d+)$"
        ).mock(side_effect=self._delete_image)
        # Starting a try: a new ACTIVE attempt with no rounds, kept and served.
        self.create_attempt = mock.post(
            path__regex=r"^/scenarios/(?P<sid>\d+)/attempts$"
        ).mock(side_effect=self._new_attempt)
        # The draft is kept like the backend keeps it: one, replaced by PUT.
        self.get_draft = mock.get("/draft").mock(side_effect=self._get_draft)
        self.put_draft = mock.put("/draft").mock(side_effect=self._put_draft)
        self.delete_draft = mock.delete("/draft").mock(side_effect=self._delete_draft)
        # Every item passes the check unless a test says otherwise.
        self.check_item = mock.post("/items/check").respond(200, json={"ok": True})
        # Saving a label echoes it back (201), like the backend.
        self.save_label = mock.post("/labels").mock(side_effect=self._save_label)

    def _save_label(self, request: httpx.Request) -> httpx.Response:
        """Like the backend: kept, and offered by GET /labels from then on."""
        sent = json.loads(request.content)
        listed = self.labels[f"{sent['kind']}_labels"]
        if sent["text"].casefold() not in [t.casefold() for t in listed]:
            listed.append(sent["text"])
        row = {"id": len(self.save_label.calls), **sent, "created_at": CREATED}
        return httpx.Response(201, json=row)

    def _image(self, request: httpx.Request, iid: str) -> httpx.Response:
        if int(iid) not in self.images:
            return httpx.Response(404, json={"detail": f"Picture {iid} not found"})
        return httpx.Response(
            200, content=self.images[int(iid)], headers={"content-type": "image/png"}
        )

    def _delete_image(self, request: httpx.Request, iid: str) -> httpx.Response:
        if self.images.pop(int(iid), None) is None:
            return httpx.Response(404, json={"detail": f"Picture {iid} not found"})
        if self.profile["avatar"] == f"image:{iid}":
            self.profile = {**self.profile, "avatar": "preset-1"}
        return httpx.Response(204)

    def _new_attempt(self, request: httpx.Request, sid: str) -> httpx.Response:
        new_id = max([a["id"] for a in self.attempts], default=90) + 1
        created = attempt(new_id, [], scenario_id=int(sid))
        self.attempts.append(created)
        return httpx.Response(201, json=created)

    def _get_draft(self, request: httpx.Request) -> httpx.Response:
        if self.draft is None:
            return httpx.Response(404, json={"detail": "There is no draft"})
        return httpx.Response(200, json={"state": self.draft, "updated_at": CREATED})

    def _put_draft(self, request: httpx.Request) -> httpx.Response:
        self.draft = json.loads(request.content)["state"]
        return httpx.Response(200, json={"state": self.draft, "updated_at": CREATED})

    def _delete_draft(self, request: httpx.Request) -> httpx.Response:
        if self.draft is None:
            return httpx.Response(404, json={"detail": "There is no draft"})
        self.draft = None
        return httpx.Response(204)

    @staticmethod
    def _page(request: httpx.Request, rows: list[dict]) -> httpx.Response:
        offset = int(request.url.params.get("offset", 0))
        limit = int(request.url.params.get("limit", 50))
        return httpx.Response(200, json=rows[offset : offset + limit])

    def _find(self, sid: str) -> dict | None:
        return next((s for s in self.scenarios if s["id"] == int(sid)), None)

    def _scenarios(self, request: httpx.Request) -> httpx.Response:
        return self._page(request, self.scenarios)

    def _scenario(self, request: httpx.Request, sid: str) -> httpx.Response:
        found = self._find(sid)
        if found is None:
            return httpx.Response(404, json={"detail": f"Scenario {sid} not found"})
        return httpx.Response(200, json=found)

    def _summary(self, request: httpx.Request, sid: str) -> httpx.Response:
        if self._find(sid) is None:
            return httpx.Response(404, json={"detail": f"Scenario {sid} not found"})
        return httpx.Response(200, json=self.summaries.get(int(sid), summary()))

    def _arguments(self, request: httpx.Request, sid: str) -> httpx.Response:
        return httpx.Response(200, json=self.arguments.get(int(sid), []))

    def _attempts(self, request: httpx.Request) -> httpx.Response:
        rows = self.attempts
        if "scenario_id" in request.url.params:
            sid = int(request.url.params["scenario_id"])
            rows = [a for a in rows if a["scenario_id"] == sid]
        return self._page(request, rows)

    def _attempt(self, request: httpx.Request, aid: str) -> httpx.Response:
        for a in self.attempts:
            if a["id"] == int(aid):
                return httpx.Response(200, json=a)
        return httpx.Response(404, json={"detail": f"Attempt {aid} not found"})

    def _outcome(self, request: httpx.Request, aid: str) -> httpx.Response:
        if int(aid) in self.outcomes:
            return httpx.Response(200, json=self.outcomes[int(aid)])
        detail = f"Attempt {aid} is still ACTIVE; close it to see the outcome"
        return httpx.Response(409, json={"detail": detail})

    def _feedback(self, request: httpx.Request, aid: str) -> httpx.Response:
        if int(aid) in self.feedback:
            return httpx.Response(200, json=self.feedback[int(aid)])
        detail = f"There is no feedback for attempt {aid} yet"
        return httpx.Response(404, json={"detail": detail})

    def outcome_calls(self) -> list[int]:
        return [
            int(re.search(r"/attempts/(\d+)/outcome", str(call.request.url)).group(1))
            for call in self.get_outcome.calls
        ]


@pytest.fixture
def mock() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        yield router


@pytest.fixture
def backend(mock: respx.MockRouter) -> FakeBackend:
    fake = FakeBackend(mock)
    fake.scenarios = [SCENARIO]
    return fake


# --- driving the page ---


def run_app(*, enter_practice: bool = True, **query: Any) -> AppTest:
    """Run the page, opened on `query` (new=1, scenario=<id> or attempt=<id>).

    The session counts as already launched, so the URL is left alone: only a
    fresh launch resets it to the Overview (see test_fresh_launch.py).
    """
    at = AppTest.from_file(APP, default_timeout=30)  # a cold run can take > 3 s
    at.session_state["launched"] = True
    for key, value in query.items():
        at.query_params[key] = str(value)
    if enter_practice and "attempt" in query:
        at.session_state["practice_entered"] = int(query["attempt"])
    return at.run()


def shown(text: str) -> str:
    """The text as the browser renders it: bold markers and Markdown escapes
    removed (an escaped "\\*" stays a literal star)."""
    text = re.sub(r"(?<!\\)\*\*", "", text)
    return re.sub(r"\\(.)", r"\1", text)


def _walk(node: Any) -> Iterator[Any]:
    children = getattr(node, "children", None)
    if isinstance(children, dict):
        for key in sorted(children):
            yield from _walk(children[key])
    else:
        yield node


def texts(at: AppTest) -> list[str]:
    """Every visible string, in page order: element text and widget labels.

    AppTest has no public walk over the whole page (main, sidebar, dialogs), so
    this reads its element tree. Each element counts once: its label, else its
    value, else its body (a caption has both a value and a body).
    """
    found: list[str] = []
    for node in _walk(at._tree):
        for attr in ("label", "value", "body"):
            value = getattr(node, attr, None)
            if isinstance(value, str) and value:
                found.append(shown(value))
                break
    return found


def has_text(at: AppTest, text: str) -> bool:
    return any(text in t for t in texts(at))


def count_text(at: AppTest, text: str) -> int:
    return sum(text in t for t in texts(at))


def index_of(at: AppTest, text: str) -> int:
    """Position of the first visible string that contains `text`."""
    for i, t in enumerate(texts(at)):
        if text in t:
            return i
    raise AssertionError(f"{text!r} is not on the page: {texts(at)}")


def htmls(at: AppTest) -> list[str]:
    """The bodies of every st.html element (the bars, the ring, the logo)."""
    return [element.proto.body for element in at.get("html")]


def choose(widget: Any, label: str, codes: tuple[str, ...] = ()) -> None:
    """Pick an option by the words shown, whether the widget holds the label
    itself or a backend code shown through format_func."""
    for value in (label, *codes):
        try:
            if str(widget.format_func(value)) == label:
                widget.set_value(value)
                return
        except (KeyError, TypeError, ValueError):
            continue
    raise AssertionError(f"no option shown as {label!r} in {widget.options}")


def button_labelled(at: AppTest, label: str, key_part: str = "") -> Any:
    [button] = [
        b for b in at.button if shown(b.label) == label and key_part in (b.key or "")
    ]
    return button
