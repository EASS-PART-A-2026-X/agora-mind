"""Regressions reported during visual review; existing contracts stay intact."""

import json
from copy import deepcopy

from conftest import SCENARIO, has_text, run_app

import api


def example_draft(backend):
    backend.scenarios = [{**SCENARIO, "is_example": True}]
    at = run_app(new=1)
    at.button(key=f"setup_example_{SCENARIO['id']}").click().run()
    assert not at.exception
    return at


def test_home_navigation_ignores_retained_creation_state(backend):
    at = example_draft(backend)
    # A direct route change or restored session can retain the previous form.
    at.query_params.clear()
    at.run()
    assert "setup" in at.session_state
    at.button(key="nav_negotiations").click().run()
    assert not at.exception
    assert not has_text(at, "Leave without saving?")
    assert at.query_params["negotiations"] == "1"


def test_draft_removal_is_saved_and_undo_restores_the_term(backend):
    at = example_draft(backend)
    original = deepcopy(at.session_state["setup"]["answers"]["items"])
    assert not at.chat_input  # the review has fields, not another chat answer
    at.button(key="draft_remove_1").click().run()
    assert not at.exception
    assert at.session_state["setup"]["answers"]["items"] == original[:1]
    assert backend.draft["answers"]["items"] == original[:1]
    assert len(at.data_editor(key="draft_items").value) == 1
    assert at.button(key="draft_remove_0").disabled
    at.button(key="setup_undo").click().run()
    assert not at.exception
    assert at.session_state["setup"]["answers"]["items"] == original
    assert len(at.data_editor(key="draft_items").value) == 2


def test_removed_term_is_absent_from_create_request(backend, mock):
    at = example_draft(backend)
    remaining = at.session_state["setup"]["answers"]["items"][1]
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at.button(key="draft_remove_0").click().run()
    at.button(key="setup_create").click().run()
    assert not at.exception
    # The API omits an empty unit_label and the backend supplies its default.
    expected = {k: v for k, v in remaining.items() if k != "unit_label" or v}
    assert json.loads(post.calls.last.request.content)["items"] == [expected]


def test_removal_reindexes_editable_chat_answers(backend):
    at = example_draft(backend)
    state = at.session_state["setup"]
    for n, item in enumerate(state["answers"]["items"]):
        state["log"].append(
            {
                "role": "you",
                "text": item["name"],
                "caption": None,
                "ref": f"item_name:{n}",
            }
        )
    at.run()
    at.button(key="draft_remove_0").click().run()
    assert not at.exception
    refs = [e["ref"] for e in at.session_state["setup"]["log"] if e.get("ref")]
    assert refs == ["item_name:0"]
    assert at.button(key="setup_change_item_name_1")
    at.button(key="setup_undo").click().run()
    assert at.button(key="setup_change_item_name_2")


def test_bundled_asset_version_changes_with_its_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "STYLESHEET", tmp_path / "agora.css")
    asset = tmp_path / "statue.webp"
    asset.write_bytes(b"first visual")
    first = api.asset_url("/app/static/statue.webp")
    assert first == api.asset_url("/app/static/statue.webp")
    asset.write_bytes(b"updated visual")
    assert first != api.asset_url("/app/static/statue.webp")
