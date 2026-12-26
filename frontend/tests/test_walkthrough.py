"""Note 6: the scripted text walkthrough is gone. "See how it works" opens
the How-it-works screen — a short video of the real app, or, until the
recording exists, real screenshots with captions. It never writes to the
backend, and it never touches a saved set-up draft.
"""

from conftest import has_text, run_app


def test_home_demo_opens_the_how_screen(backend, mock):
    at = run_app()
    at.button(key="home_demo").click().run()
    assert not at.exception
    assert at.query_params["how"] == "1"
    assert has_text(at, "How it works")
    assert has_text(at, "Pick what to practise")
    assert has_text(at, "Practise the conversation")
    assert has_text(at, "See how it went")
    assert "walkthrough" not in at.session_state
    # Opening the screen only reads (each rerun re-fetches): no writes.
    assert all(call.request.method == "GET" for call in mock.calls)


def test_how_screen_start_practising_opens_the_setup(backend, mock):
    at = run_app()
    at.button(key="home_demo").click().run()
    at.button(key="how_start").click().run()
    assert not at.exception
    assert at.query_params["new"] == "1"
    assert has_text(at, "Let's set this up together")
    assert all(call.request.method == "GET" for call in mock.calls)


def test_demo_exit_preserves_a_saved_setup(backend, mock):
    backend.draft = {
        "answers": {"title": "My terms", "items": []},
        "log": [{"role": "you", "text": "My terms"}],
        "history": [],
        "step": "counterpart",
    }
    at = run_app()
    at.button(key="home_demo").click().run()
    assert has_text(at, "How it works")
    at.button(key="nav_home").click().run()
    assert not at.exception
    assert at.button(key="overview_draft").label.startswith("Continue setup · My terms")
    assert all(call.request.method == "GET" for call in mock.calls)
    at.button(key="home_demo").click().run()
    assert at.query_params["how"] == "1"


def test_classroom_demo_has_one_theme_even_on_old_links(backend, monkeypatch):
    import api

    monkeypatch.setattr(api, "DEMO_MODE", True)
    at = run_app(theme="dark")
    assert not at.exception
    assert "appearance_theme" not in [widget.key for widget in at.get("pills")]
    assert not any("mark-dark.svg" in element.proto.body for element in at.get("html"))
    at.button(key="nav_negotiations").click().run()
    at.button(key="neg_action_4").click().run()
    assert "theme" not in at.query_params
    assert has_text(at, "The negotiation room")
