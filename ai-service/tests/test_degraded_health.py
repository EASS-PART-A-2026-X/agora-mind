"""Health distinguishes a local handoff from a deliberately local primary."""

import pytest

from app import main


@pytest.mark.parametrize(
    ("primary", "ready", "expected_model", "degraded"),
    [
        (
            "google:gemini-2.5-flash",
            {None, "groq:test"},
            "google:gemini-2.5-flash",
            False,
        ),
        ("google:gemini-2.5-flash", {"groq:test"}, "groq:test", False),
        ("google:gemini-2.5-flash", {"ollama:gemma3:4b"}, "ollama:gemma3:4b", True),
        ("ollama:gemma3:4b", {None}, "ollama:gemma3:4b", False),
        ("google:gemini-2.5-flash", set(), "google:gemini-2.5-flash", False),
    ],
)
def test_health_flags_only_local_handoff(
    monkeypatch, primary, ready, expected_model, degraded
):
    monkeypatch.setenv("AI_MODEL", primary)
    monkeypatch.setenv("AI_BACKUP_MODEL", "groq:test")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("AI_FALLBACK_MODEL", "ollama:gemma3:4b")
    monkeypatch.setattr(main, "available", lambda name: name in ready)
    result = main.health()
    assert result["model"] == expected_model
    assert result.get("degraded", False) is degraded


def test_health_clears_notice_after_cloud_recovers(monkeypatch):
    monkeypatch.setenv("AI_MODEL", "google:gemini-2.5-flash")
    monkeypatch.setenv("AI_FALLBACK_MODEL", "ollama:gemma3:4b")
    monkeypatch.setenv("AI_BACKUP_MODEL", "")
    monkeypatch.setattr(main, "available", lambda name: name is not None)
    assert main.health()["degraded"] is True
    monkeypatch.setattr(main, "available", lambda name: True)
    assert "degraded" not in main.health()
