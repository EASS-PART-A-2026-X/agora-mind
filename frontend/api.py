"""HTTP calls to the socratic-mind backend. The only module that uses httpx.

Every failure leaves this module as a BackendError whose str() is a sentence
the page can show as is (the "Error states" table in CLAUDE.md).
"""

import os
from typing import Any, TypedDict

import httpx

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
TIMEOUT = httpx.Timeout(10.0, connect=2.0)

# The request never left this machine, so nothing changed on the backend.
NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.UnsupportedProtocol)


class Dilemma(TypedDict):
    """Mirrors the backend's Dilemma response."""

    id: int
    title: str
    prompt: str
    category: str


class SocraticSession(TypedDict):
    """Mirrors the backend's SocraticSession response."""

    id: int
    dilemma_id: int
    thesis: str
    state: str
    created_at: str


class BackendError(Exception):
    """Any backend failure. str(error) is a message to show the user."""


class BackendUnavailable(BackendError):
    """Nothing reached the backend (refused, DNS, connect timeout): safe to retry."""


class BackendNoAnswer(BackendError):
    """The request was sent but no reply came back: the outcome is unknown."""


def _request(
    method: str, path: str, *, conflict: str | None = None, **kwargs: Any
) -> httpx.Response:
    """Send one request. `conflict` is the caller's sentence for a 409."""
    kwargs.setdefault("timeout", TIMEOUT)
    try:
        response = httpx.request(method, f"{BACKEND_URL}{path}", **kwargs)
    except NOT_SENT as exc:  # must come first: these are TransportErrors too
        raise BackendUnavailable(
            f"Cannot reach the backend at {BACKEND_URL}. Start it (uv run uvicorn "
            "app.main:app --reload in backend/) and press Refresh."
        ) from exc
    except httpx.TransportError as exc:  # sent, but no full reply
        if method == "GET":
            raise BackendNoAnswer(
                "The backend took too long to answer. Press Refresh to try again."
            ) from exc
        raise BackendNoAnswer(
            "The backend did not answer in time. Your change may have been saved. "
            "Press Refresh and check before trying again."
        ) from exc
    if response.is_error:
        raise BackendError(_friendly(response, conflict))
    return response


def _json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError as exc:
        raise BackendError(
            f"The service at {BACKEND_URL} did not answer like the socratic-mind "
            "API. Check BACKEND_URL."
        ) from exc


def _friendly(response: httpx.Response, conflict: str | None) -> str:
    match response.status_code:
        case 422:
            try:
                problems = [
                    f"{err['loc'][-1]}: {err['msg']}"
                    for err in response.json()["detail"]
                ]
            except (ValueError, KeyError, IndexError, TypeError):
                return "The backend failed (422). Check its logs."
            return "Please fix: " + "; ".join(problems)
        case 404:
            return "That item no longer exists. Press Refresh."
        case 409 if conflict:
            return conflict
        case code:
            return f"The backend failed ({code}). Check its logs."


# --- Dilemmas ---


def list_dilemmas() -> list[Dilemma]:
    return _json(_request("GET", "/dilemmas"))


def create_dilemma(title: str, prompt: str, category: str) -> Dilemma:
    body = {"title": title, "prompt": prompt, "category": category}
    return _json(_request("POST", "/dilemmas", json=body))


def update_dilemma(dilemma_id: int, title: str, prompt: str, category: str) -> Dilemma:
    body = {"title": title, "prompt": prompt, "category": category}
    return _json(_request("PATCH", f"/dilemmas/{dilemma_id}", json=body))


def delete_dilemma(dilemma_id: int) -> None:
    _request(  # 204, no body to parse
        "DELETE",
        f"/dilemmas/{dilemma_id}",
        conflict="This dilemma still has sessions. "
        "Delete them in the Sessions tab first.",
    )


# --- Sessions ---


def list_sessions() -> list[SocraticSession]:
    return _json(_request("GET", "/sessions"))


def create_session(dilemma_id: int, thesis: str) -> SocraticSession:
    body = {"dilemma_id": dilemma_id, "thesis": thesis}
    return _json(_request("POST", "/sessions", json=body))


def update_session(
    session_id: int, *, thesis: str | None = None, state: str | None = None
) -> SocraticSession:
    """PATCH only the fields given: thesis and/or state, nothing else."""
    body = {}
    if thesis is not None:
        body["thesis"] = thesis
    if state is not None:
        body["state"] = state
    return _json(
        _request(
            "PATCH",
            f"/sessions/{session_id}",
            json=body,
            conflict="This session has already moved on or is completed. "
            "Press Refresh to see where it stands.",
        )
    )


def delete_session(session_id: int) -> None:
    _request("DELETE", f"/sessions/{session_id}")  # 204, no body to parse
