"""Writes from open sockets share the per-account limits in the demo."""

from concurrent.futures import ThreadPoolExecutor

import pytest

import api


def test_parallel_tabs_share_a_bounded_window(monkeypatch):
    budget = api._DemoWrites()
    monkeypatch.setattr(api, "monotonic", lambda: 100)

    def edit(_):
        try:
            budget.admit("/profile")
        except api.BackendError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(edit, range(150))) == 90
    monkeypatch.setattr(api, "monotonic", lambda: 160)
    assert edit(0)


def test_model_limit_blocks_before_http_but_allows_read_and_close(monkeypatch, mock):
    monkeypatch.setattr(api, "DEMO_MODE", True)
    monkeypatch.setattr(api, "_demo_writes", api._DemoWrites())
    monkeypatch.setattr(api, "monotonic", lambda: 10)
    for _ in range(10):
        for action in ("rounds", "feedback", "fork"):
            api._demo_writes.admit(f"/attempts/3/{action}")
    before = len(mock.calls)
    with pytest.raises(api.BackendError, match="Nothing was sent"):
        api._request("POST", "/attempts/3/rounds")
    assert len(mock.calls) == before
    mock.get("/attempts/3/feedback").respond(200, json={})
    mock.post("/attempts/3/close").respond(200, json={})
    assert api._request("GET", "/attempts/3/feedback").status_code == 200
    assert api._request("POST", "/attempts/3/close").status_code == 200
