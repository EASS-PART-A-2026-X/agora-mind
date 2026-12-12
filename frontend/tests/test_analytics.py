"""Anonymous analytics in the frontend: off without a key, one event per screen
visit, and the session's id on every backend call."""

import contextvars
import re

import pytest
from conftest import SCENARIO, has_text, run_app

import api

NOTE = "Anonymous usage analytics: counts only, never what you type."


class FakePostHog:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict]] = []

    def capture(self, event, *, distinct_id, properties):
        self.events.append((event, distinct_id, properties))

    def shutdown(self):
        pass


@pytest.fixture
def fake(monkeypatch) -> FakePostHog:
    fake = FakePostHog()
    monkeypatch.setattr(api, "_posthog", fake)
    return fake


def screens(fake) -> list[str]:
    return [props["screen"] for event, _, props in fake.events]


# --- off unless POSTHOG_API_KEY is set ---


@pytest.mark.parametrize("key", ["", "   "])
def test_an_empty_key_means_no_client(key):
    assert api._make_posthog(key, "") is None


def test_tests_run_with_analytics_off():
    assert api._posthog is None
    assert not api.analytics_enabled()
    api.track_screen("overview")  # a no-op, no error


def test_without_a_key_the_sidebar_says_nothing(backend):
    at = run_app()
    assert not has_text(at, NOTE)


# --- one event per screen visit ---


def test_track_screen_sends_the_screen_and_the_session_id(fake):
    def in_a_session():
        api.set_analytics_id("ab" * 16)
        api.track_screen("room")

    contextvars.copy_context().run(in_a_session)
    assert fake.events == [("screen_viewed", "ab" * 16, {"screen": "room"})]


def test_a_rerun_on_the_same_screen_sends_nothing(backend, fake):
    at = run_app()
    assert screens(fake) == ["overview"]
    at.run()
    at.run()
    assert screens(fake) == ["overview"]
    assert has_text(at, NOTE)


@pytest.mark.parametrize(
    ("query", "screen"),
    [
        ({}, "overview"),
        ({"new": 1}, "setup"),
        ({"scenario": SCENARIO["id"]}, "room"),
    ],
)
def test_each_screen_has_its_name(backend, fake, query, screen):
    run_app(**query)
    assert screens(fake) == [screen]


def test_moving_to_another_screen_sends_it(backend, fake):
    at = run_app()
    at.query_params["scenario"] = str(SCENARIO["id"])
    at.run()
    assert screens(fake) == ["overview", "room"]


def test_events_carry_only_the_screen(backend, fake):
    run_app(scenario=SCENARIO["id"])
    [(event, distinct, props)] = fake.events
    assert event == "screen_viewed"
    assert re.fullmatch(r"[0-9a-f]{32}", distinct)
    assert props == {"screen": "room"}


# --- the id on every backend call ---


def test_every_backend_call_carries_the_session_id(backend):
    at = run_app()
    session = at.session_state["analytics_id"]
    assert re.fullmatch(r"[0-9a-f]{32}", session)
    calls = list(backend.mock.calls)
    assert calls
    assert {call.request.headers.get("X-Analytics-Id") for call in calls} == {session}
    at.run()  # the same session keeps its id
    assert at.session_state["analytics_id"] == session


def test_without_an_id_no_header_is_sent(mock):
    route = mock.get("/scenarios/4").respond(200, json=SCENARIO)

    def no_session():
        api.set_analytics_id(None)
        api.get_scenario(4)

    contextvars.copy_context().run(no_session)
    assert "X-Analytics-Id" not in route.calls.last.request.headers


def test_new_ids_are_random_hex():
    first, second = api.new_analytics_id(), api.new_analytics_id()
    assert first != second
    assert re.fullmatch(r"[0-9a-f]{32}", first)
