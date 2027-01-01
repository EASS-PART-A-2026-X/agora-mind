"""A short cloud incident must not turn the rest of a session into Gemma.

Real agents and validators, fake providers and virtual time; no model calls.
Existing routing tests keep covering the opt-out defaults.
"""

import pytest
from fastapi import HTTPException
from pydantic_ai.usage import UsageLimits

from app import main, model_routing
from tests import test_fallback_chain as chain_tests
from tests.test_fallback_chain import (
    BODIES,
    ENDPOINTS,
    GROQ,
    LOCAL,
    PRIMARY,
    http,
)

chain = chain_tests.chain
clock = chain_tests.clock
providers = chain_tests.providers
timed = chain_tests.timed


@pytest.fixture(autouse=True)
def cloud_recovery(chain, monkeypatch):
    monkeypatch.setenv("AI_BACKUP_RETRIES", "1")
    monkeypatch.setenv("AI_BUSY_COOLDOWN_SECONDS", "15")
    monkeypatch.setenv("AI_BACKUP_BUSY_COOLDOWN_SECONDS", "15")
    monkeypatch.setenv("AI_PRIMARY_TIMEOUTS", "10,12,25")
    monkeypatch.setenv("AI_BACKUP_TIMEOUTS", "5,6,20")


@ENDPOINTS
@pytest.mark.parametrize("code", [408, 498, 500, 502, 503, 504])
def test_short_groq_incident_recovers_without_gemma(providers, timed, path, code):
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, http(code), None)
    [(answer, seconds)] = timed(path)
    assert not isinstance(answer, HTTPException)
    assert providers.calls == [PRIMARY, GROQ, GROQ]
    assert 0.35 <= seconds <= 0.45
    assert not main.backup_pause.active()
    assert main.daily_cap._count == 2  # shared retries don't consume another run
    if path == "feedback":
        assert answer.model == GROQ


@ENDPOINTS
def test_persistent_groq_failure_still_reaches_gemma(providers, timed, path):
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, http(503))
    [(answer, seconds)] = timed(path)
    assert not isinstance(answer, HTTPException)
    assert providers.tried() == [PRIMARY, GROQ, LOCAL]
    assert providers.calls.count(GROQ) == 2
    assert seconds < main.LOCAL_DEADLINES[path]


@pytest.mark.parametrize("code", [400, 401, 403, 404, 413, 422, 429])
def test_groq_quota_and_rejected_requests_are_not_retried(providers, timed, code):
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, http(code))
    timed("assess")
    assert providers.calls.count(GROQ) == 1


def test_retry_respects_short_retry_after(providers, timed):
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, http(503, headers={"retry-after": "1"}), None)
    [(answer, seconds)] = timed("assess")
    assert not isinstance(answer, HTTPException)
    assert providers.calls == [PRIMARY, GROQ, GROQ]
    assert seconds == pytest.approx(1)


def test_long_retry_after_hands_off_instead_of_waiting(providers, timed):
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, http(503, headers={"retry-after": "30"}))
    [(answer, seconds)] = timed("assess")
    assert not isinstance(answer, HTTPException)
    assert providers.calls == [PRIMARY, GROQ, LOCAL]
    assert seconds == 0


@ENDPOINTS
def test_retry_and_slow_clouds_cannot_exceed_total_deadline(providers, timed, path):
    providers.set(PRIMARY, 1000)
    providers.set(GROQ, http(503), 1000)
    providers.set(LOCAL, 1000)
    [(answer, seconds)] = timed(path)
    assert answer.status_code == 504
    assert providers.calls[:3] == [PRIMARY, GROQ, GROQ]
    assert providers.calls[3:] and set(providers.calls[3:]) == {LOCAL}
    assert providers.tried() == [PRIMARY, GROQ, LOCAL]
    assert seconds == pytest.approx(main.LOCAL_DEADLINES[path], abs=0.6)


@ENDPOINTS
def test_cloud_latency_inside_revised_share_does_not_trigger_handoff(
    providers, timed, path
):
    providers.set(PRIMARY, {"assess": 9, "reply": 11, "feedback": 24}[path])
    [(answer, _)] = timed(path)
    assert not isinstance(answer, HTTPException)
    assert providers.calls == [PRIMARY]


def test_transient_pause_recovers_without_shortening_quota_pause(
    client, providers, clock
):
    providers.set(PRIMARY, http(429, headers={"Retry-After": "300"}))
    providers.set(GROQ, http(503), http(503), None)
    assert client.post("/assess", json=BODIES["assess"]).status_code == 200
    assert providers.calls == [PRIMARY, GROQ, GROQ, LOCAL]
    clock[0] += 16
    assert main.quota_pause.active()
    assert not main.backup_pause.active()
    assert client.get("/health").json()["model"] == GROQ
    assert client.post("/assess", json=BODIES["assess"]).status_code == 200
    assert providers.calls[-1] == GROQ


def test_unknown_groq_quota_still_pauses_for_sixty_seconds(client, providers, clock):
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, http(429))
    assert client.post("/assess", json=BODIES["assess"]).status_code == 200
    clock[0] += 16
    assert main.backup_pause.active()
    clock[0] += 45
    assert not main.backup_pause.active()


def test_google_recovers_after_short_transient_pause(client, providers, clock):
    providers.set(PRIMARY, http(503), None)
    assert client.post("/assess", json=BODIES["assess"]).status_code == 200
    assert client.get("/health").json()["model"] == GROQ
    clock[0] += 16
    assert client.get("/health").json()["model"] == PRIMARY
    assert client.post("/assess", json=BODIES["assess"]).status_code == 200
    assert providers.calls == [PRIMARY, GROQ, PRIMARY]


def test_retry_shares_usage_limit_without_shopping_for_more_budget(
    providers, timed, monkeypatch
):
    monkeypatch.setattr(main, "ASSESS_LIMITS", UsageLimits(request_limit=1))
    providers.set(PRIMARY, http(429))
    providers.set(GROQ, http(503), None)
    [(answer, _)] = timed("assess")
    assert answer.status_code == 429
    assert providers.calls == [PRIMARY, GROQ]
    assert not main.backup_pause.active()


@pytest.mark.parametrize(("value", "expected"), [("-1", 0), ("9", 1), ("bad", 0)])
def test_backup_retry_setting_is_bounded(monkeypatch, value, expected):
    monkeypatch.setenv("AI_BACKUP_RETRIES", value)
    assert model_routing.backup_retries() == expected
