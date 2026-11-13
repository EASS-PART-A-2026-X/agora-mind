"""HTTP calls to the socratic-mind backend. The only module that uses httpx."""

import os

import httpx

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
TIMEOUT = httpx.Timeout(10.0, connect=2.0)

# The page catches this without importing httpx itself.
HTTPStatusError = httpx.HTTPStatusError


def list_dilemmas() -> list[dict]:
    r = httpx.get(f"{BACKEND_URL}/dilemmas", timeout=TIMEOUT)
    r.raise_for_status()  # 4xx/5xx -> httpx.HTTPStatusError
    return r.json()


def create_dilemma(title: str, prompt: str, category: str) -> dict:
    r = httpx.post(
        f"{BACKEND_URL}/dilemmas",
        json={"title": title, "prompt": prompt, "category": category},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def update_dilemma(dilemma_id: int, title: str, prompt: str, category: str) -> dict:
    r = httpx.patch(
        f"{BACKEND_URL}/dilemmas/{dilemma_id}",
        json={"title": title, "prompt": prompt, "category": category},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def delete_dilemma(dilemma_id: int) -> None:
    r = httpx.delete(f"{BACKEND_URL}/dilemmas/{dilemma_id}", timeout=TIMEOUT)
    r.raise_for_status()  # 204, no body to parse


def list_sessions() -> list[dict]:
    r = httpx.get(f"{BACKEND_URL}/sessions", timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def create_session(dilemma_id: int, thesis: str) -> dict:
    r = httpx.post(
        f"{BACKEND_URL}/sessions",
        json={"dilemma_id": dilemma_id, "thesis": thesis},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def update_session(
    session_id: int, *, thesis: str | None = None, state: str | None = None
) -> dict:
    """PATCH only the fields given: thesis and/or state, nothing else."""
    body = {}
    if thesis is not None:
        body["thesis"] = thesis
    if state is not None:
        body["state"] = state
    r = httpx.patch(f"{BACKEND_URL}/sessions/{session_id}", json=body, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def delete_session(session_id: int) -> None:
    r = httpx.delete(f"{BACKEND_URL}/sessions/{session_id}", timeout=TIMEOUT)
    r.raise_for_status()  # 204, no body to parse
