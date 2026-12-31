"""Keep the warning until in-flight local work ends, despite cloud recovery."""

import asyncio

import pytest

from app import main
from app.model_routing import local_fallback_active, select_model


def test_cloud_recovery_does_not_hide_an_active_local_reply(monkeypatch):
    monkeypatch.setenv("AI_MODEL", "google:test")
    monkeypatch.setattr(main, "available", lambda name: True)
    assert not local_fallback_active()
    with select_model("ollama:gemma3:4b"):
        result = main.health()
        assert result["model"] == "google:test"
        assert result["degraded"] is True
    assert not local_fallback_active()
    assert "degraded" not in main.health()


def test_exception_clears_the_active_handoff():
    with pytest.raises(RuntimeError), select_model("ollama:gemma3:4b"):
        assert local_fallback_active()
        raise RuntimeError("synthetic failure")
    assert not local_fallback_active()


def test_overlapping_requests_and_cancellation_do_not_clear_each_other():
    async def exercise():
        started = [asyncio.Event(), asyncio.Event()]
        finish = [asyncio.Event(), asyncio.Event()]

        async def local(index):
            with select_model("ollama:gemma3:4b"):
                started[index].set()
                await finish[index].wait()

        tasks = [asyncio.create_task(local(i)) for i in range(2)]
        try:
            await asyncio.gather(*(event.wait() for event in started))
            assert local_fallback_active()
            finish[0].set()
            await tasks[0]
            assert local_fallback_active()
            tasks[1].cancel()
            with pytest.raises(asyncio.CancelledError):
                await tasks[1]
            assert not local_fallback_active()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    with asyncio.Runner(loop_factory=asyncio.new_event_loop) as runner:
        runner.run(exercise())


@pytest.mark.parametrize("name", [None, "groq:test"])
def test_cloud_requests_do_not_raise_the_local_warning(name):
    with select_model(name):
        assert not local_fallback_active()
