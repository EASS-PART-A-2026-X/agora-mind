"""Creating must survive the rerun that commits a last field edit."""

import json

from conftest import SCENARIO, run_app


def test_create_commits_pending_title_and_posts_once(backend, mock):
    backend.scenarios = [{**SCENARIO, "is_example": True}]
    at = run_app(new=1)
    at.button(key=f"setup_example_{SCENARIO['id']}").click().run()
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at.text_input(key="draft_title").set_value("Updated before creating")
    at.button(key="setup_create").click().run()
    assert not at.exception
    assert post.call_count == 1
    assert (
        json.loads(post.calls.last.request.content)["title"]
        == "Updated before creating"
    )
    assert at.query_params.get("scenario") == str(SCENARIO["id"])
    assert at.query_params.get("view") == "intro"
