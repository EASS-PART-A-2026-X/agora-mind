"""api.py on its own: exact bodies, the timeout, paging, and the error boundary.

Every error leaves api.py as a BackendError whose text is a sentence from the
UI contract in CLAUDE.md ("States and errors").
"""

import json
from datetime import date, time

import httpx
import pytest
from conftest import BASE, SCENARIO, attempt, round_

import api


def body(route) -> dict:
    return json.loads(route.calls.last.request.content)


# --- exact bodies ---


def test_send_round_posts_exactly_the_message(mock) -> None:
    route = mock.post("/attempts/12/rounds").respond(201, json=round_(202, 12, 2, "Hi"))
    assert api.send_round(12, "Hi")["number"] == 2
    assert body(route) == {"user_message": "Hi"}


def test_fork_posts_exactly_from_round_and_message(mock) -> None:
    route = mock.post("/attempts/12/fork").respond(201, json=attempt(15, []))
    api.fork_attempt(12, 3, "Another way")
    assert body(route) == {"from_round": 3, "user_message": "Another way"}


@pytest.mark.parametrize("outcome", ["DEAL", "NO_DEAL"])
def test_close_posts_exactly_the_outcome(mock, outcome) -> None:
    route = mock.post("/attempts/12/close").respond(200, json=attempt(12, []))
    api.close_attempt(12, outcome)
    assert body(route) == {"outcome": outcome}


def test_create_scenario_posts_exactly_the_fields(mock) -> None:
    route = mock.post("/scenarios").respond(201, json=SCENARIO)
    items = [
        {
            "name": "Rent",
            "unit": "CURRENCY",
            "direction": "LESS",
            "start_value": 5.0,
            "target_value": 4.0,
            "walk_away_value": 4.5,
        }
    ]
    api.create_scenario(
        title="T", counterpart="the landlord", kind="PURCHASE", difficulty="EASY",
        items=items,
    )  # fmt: skip
    assert body(route) == {
        "title": "T",
        "kind": "PURCHASE",
        "counterpart": "the landlord",
        "difficulty": "EASY",
        "items": items,
    }
    api.create_scenario(
        title="T", counterpart="x", kind="PURCHASE", difficulty="EASY", items=items,
        meeting_at="2026-12-03T09:00:00Z",
    )  # fmt: skip
    assert body(route)["meeting_at"] == "2026-12-03T09:00:00Z"


def test_create_scenario_sends_role_and_traits_only_when_given(mock) -> None:
    """Round 5: an example's counterpart role and traits were dropped at
    creation. They are sent when the set-up copied them, and left out
    otherwise — a set-up typed from scratch sends neither."""
    route = mock.post("/scenarios").respond(201, json=SCENARIO)
    args = {"title": "T", "counterpart": "c", "kind": "PURCHASE", "items": []}
    api.create_scenario(**args)
    assert "counterpart_role" not in body(route)
    assert "counterpart_traits" not in body(route)
    api.create_scenario(
        **args,
        counterpart_role="Private seller",
        counterpart_traits=["Patient", "Knows the market"],
    )
    assert body(route)["counterpart_role"] == "Private seller"
    assert body(route)["counterpart_traits"] == ["Patient", "Knows the market"]


def test_update_scenario_sends_only_the_given_fields(mock) -> None:
    route = mock.patch("/scenarios/4").respond(200, json=SCENARIO)
    api.update_scenario(4, {"title": "New"})
    assert body(route) == {"title": "New"}
    api.update_scenario(4, {"meeting_at": None, "counterpart_traits": ["Calm"]})
    assert body(route) == {"meeting_at": None, "counterpart_traits": ["Calm"]}
    with pytest.raises(ValueError):
        api.update_scenario(4, {"hidden_limit": 1})
    assert route.call_count == 2


def test_create_attempt_and_deletes_have_no_body(mock) -> None:
    create = mock.post("/scenarios/4/attempts").respond(201, json=attempt(11, []))
    del_attempt = mock.delete("/attempts/11").respond(204)
    del_scenario = mock.delete("/scenarios/4").respond(204)
    assert api.create_attempt(4)["id"] == 11
    assert api.delete_attempt(11) is None
    assert api.delete_scenario(4) is None
    for route in (create, del_attempt, del_scenario):
        assert route.calls.last.request.content == b""


# --- every call: base URL and timeout ---


def test_every_call_uses_the_explicit_timeout(mock) -> None:
    route = mock.get("/scenarios/4").respond(200, json=SCENARIO)
    api.get_scenario(4)
    request = route.calls.last.request
    assert str(request.url) == f"{BASE}/scenarios/4"
    assert request.extensions["timeout"] == {
        "connect": 2.0,
        "read": 10.0,
        "write": 10.0,
        "pool": 10.0,
    }


# --- lists are read page by page ---


def test_list_attempts_filters_and_reads_every_page(mock) -> None:
    first = [attempt(i, []) for i in range(1, 101)]
    second = [attempt(101, []), attempt(102, [])]
    route = mock.get("/attempts").mock(
        side_effect=[httpx.Response(200, json=first), httpx.Response(200, json=second)]
    )
    rows = api.list_attempts(4)
    assert [a["id"] for a in rows] == list(range(1, 103))
    params = [dict(call.request.url.params) for call in route.calls]
    assert params == [
        {"scenario_id": "4", "offset": "0", "limit": "100"},
        {"scenario_id": "4", "offset": "100", "limit": "100"},
    ]


def test_list_scenarios_stops_on_a_short_page(mock) -> None:
    route = mock.get("/scenarios").respond(200, json=[SCENARIO])
    assert api.list_scenarios() == [SCENARIO]
    assert route.call_count == 1


# --- the error boundary ---


@pytest.mark.parametrize(
    "exc", [httpx.ConnectError("refused"), httpx.ConnectTimeout("slow")]
)
def test_backend_down(mock, exc) -> None:
    mock.get("/health").mock(side_effect=exc)
    with pytest.raises(api.BackendUnavailable) as caught:
        api.health()
    assert str(caught.value) == (
        f"Can't reach the backend at {BASE}. Start it, then reload this page."
    )


def test_lost_reply_after_sending_a_message(mock) -> None:
    mock.post("/attempts/12/rounds").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(api.BackendNoAnswer) as caught:
        api.send_round(12, "Hi")
    assert str(caught.value) == (
        "Your message may have been saved. Reload the page to check before "
        "sending it again."
    )


def test_lost_reply_after_a_fork_is_about_the_message(mock) -> None:
    mock.post("/attempts/12/fork").mock(side_effect=httpx.RemoteProtocolError("x"))
    with pytest.raises(api.BackendNoAnswer) as caught:
        api.fork_attempt(12, 1, "Hi")
    assert str(caught.value) == api.MESSAGE_MAYBE_SAVED


def test_lost_reply_after_another_write_is_about_the_change(mock) -> None:
    mock.post("/attempts/12/close").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(api.BackendNoAnswer) as caught:
        api.close_attempt(12, "DEAL")
    assert str(caught.value) == (
        "Your change may have been saved. Reload the page to check before trying again."
    )


def test_slow_read(mock) -> None:
    mock.get("/attempts/12").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(api.BackendNoAnswer) as caught:
        api.get_attempt(12)
    assert "Reload the page" in str(caught.value)


def test_422_becomes_sentences_naming_the_field(mock) -> None:
    detail = [
        {
            "loc": ["body", "items", 0, "target_value"],
            "msg": "Value error, target_value must be greater than start_value "
            "when direction is MORE",
            "type": "value_error",
        },
        {"loc": ["body", "title"], "msg": "Field required", "type": "missing"},
    ]
    mock.post("/scenarios").respond(422, json={"detail": detail})
    with pytest.raises(api.InvalidInput) as caught:
        api.create_scenario(
            title="", counterpart="x", kind="PURCHASE", difficulty="EASY", items=[]
        )
    assert str(caught.value) == (
        "Item 1 target: target_value must be greater than start_value when "
        "direction is MORE. Title: Field required."
    )
    assert caught.value.detail == detail


def test_422_with_a_string_detail_keeps_the_backends_sentence(mock) -> None:
    mock.post("/scenarios").respond(
        422, json={"detail": "The draft is larger than 20 KB."}
    )
    with pytest.raises(api.BackendError) as caught:
        api.create_scenario(
            title="", counterpart="x", kind="PURCHASE", difficulty="EASY", items=[]
        )
    assert str(caught.value) == (
        "The draft is larger than 20 KB. Reload the page and try again."
    )


@pytest.mark.parametrize(
    ("loc", "label"),
    [
        (["body", "counterpart"], "Who's on the other side?"),
        (["body", "context"], "Context"),
        (["body", "items", 0, "walk_away_value"], "Item 1 floor"),
        (["body", "meeting_at"], "Date"),
        (["body", "counterpart_traits", 0], "Traits"),
        (["body", "text"], "Your argument"),
        (["body", "items"], "Items"),
        (["body", "items", 1], "Item 2"),
        (["body", "items", 1, "start_value"], "Item 2 now"),
        (["body", "items", 2, "name"], "Item 3 name"),
        (["body", "user_message"], "Your message"),
        (["body"], "Form"),
    ],
)
def test_422_field_labels(loc, label) -> None:
    text = api.describe_422([{"loc": loc, "msg": "is wrong", "type": "x"}])
    assert text == f"{label}: is wrong."


def test_422_item_numbers_follow_the_rows_the_user_filled() -> None:
    """Item 2 left blank and not sent: the second item sent is row 3."""
    detail = [{"loc": ["body", "items", 1, "name"], "msg": "too long", "type": "x"}]
    assert api.describe_422(detail, item_numbers=[1, 3]) == "Item 3 name: too long."


@pytest.mark.parametrize(
    ("path", "call", "sentence"),
    [
        (
            "/scenarios/4",
            lambda: api.get_scenario(4),
            "That negotiation no longer exists. Pick another one from My negotiations.",
        ),
        (
            "/attempts/12",
            lambda: api.get_attempt(12),
            "That try no longer exists. Open the negotiation to see the others.",
        ),
    ],
)
def test_404(mock, path, call, sentence) -> None:
    resource = "Scenario 4" if path.startswith("/scenarios") else "Attempt 12"
    mock.get(path).respond(404, json={"detail": f"{resource} not found"})
    with pytest.raises(api.NotFound) as caught:
        call()
    assert str(caught.value) == sentence


def test_409s_are_explained(mock) -> None:
    detail = {"detail": "Scenario 4 has attempts and can no longer be edited"}
    mock.patch("/scenarios/4").respond(409, json=detail)
    mock.delete("/scenarios/4").respond(409, json=detail)
    mock.delete("/attempts/11").respond(
        409, json={"detail": "Attempt 11 has forks; delete them first"}
    )
    cases = [
        (
            lambda: api.update_scenario(4, {"title": "x"}),
            "This negotiation already has tries, so its kind, difficulty and "
            "items can't change. Start a new one instead.",
        ),
        (
            lambda: api.delete_scenario(4),
            "This negotiation already has tries, so it can't be deleted. "
            "Delete its tries first.",
        ),
        (
            lambda: api.delete_attempt(11),
            "Delete the tries branched from this one first.",
        ),
    ]
    for call, sentence in cases:
        with pytest.raises(api.Conflict) as caught:
            call()
        assert str(caught.value) == sentence


@pytest.mark.parametrize(
    ("detail", "sentence"),
    [
        (
            "There is no offer on the table yet",
            "There is no offer on the table yet. Send a message first.",
        ),
        (
            "The counterpart would not agree to these terms.",
            "The counterpart would not agree to these terms. Send another message "
            "and try again.",
        ),
        (
            "Attempt 12 is already closed",
            "Attempt 12 is already closed. Reload the page to see how it went.",
        ),
    ],
)
def test_close_409_adds_a_next_step(mock, detail, sentence) -> None:
    mock.post("/attempts/12/close").respond(409, json={"detail": detail})
    with pytest.raises(api.Conflict) as caught:
        api.close_attempt(12, "DEAL")
    assert str(caught.value) == sentence
    assert caught.value.detail == detail


def test_round_409_adds_reload(mock) -> None:
    detail = "Attempt 12 already has 10 rounds; close it"
    mock.post("/attempts/12/rounds").respond(409, json={"detail": detail})
    with pytest.raises(api.Conflict) as caught:
        api.send_round(12, "Hi")
    assert str(caught.value) == f"{detail}. Reload the page to see the latest state."


@pytest.mark.parametrize("status", [400, 500, 502])
def test_other_status(mock, status) -> None:
    mock.get("/scenarios/4").respond(status, text="oops")
    with pytest.raises(api.BackendError) as caught:
        api.get_scenario(4)
    assert str(caught.value) == (
        f"Something went wrong (HTTP {status}). Reload the page and try again."
    )


def test_not_json(mock) -> None:
    mock.get("/scenarios/4").respond(200, text="<html>")
    with pytest.raises(api.BackendError) as caught:
        api.get_scenario(4)
    assert "Check BACKEND_URL" in str(caught.value)


# --- arguments and the summary ---


def test_argument_calls_send_exactly_their_fields(mock) -> None:
    created = {"id": 31, "scenario_id": 4, "text": "x", "priority": "LEAD"}
    post = mock.post("/scenarios/4/arguments").respond(201, json=created)
    patch = mock.patch("/arguments/31").respond(200, json=created)
    delete = mock.delete("/arguments/31").respond(204)
    listing = mock.get("/scenarios/4/arguments").respond(200, json=[created])

    api.create_argument(4, "I have data.", "LEAD")
    assert body(post) == {"text": "I have data.", "priority": "LEAD"}
    api.update_argument(31, {"priority": "BACKUP"})
    assert body(patch) == {"priority": "BACKUP"}
    with pytest.raises(ValueError):
        api.update_argument(31, {"position": 2})
    assert api.delete_argument(31) is None
    assert delete.calls.last.request.content == b""
    assert api.list_arguments(4) == [created]
    assert listing.call_count == 1


def test_eleventh_argument_is_explained(mock) -> None:
    detail = {"detail": "A negotiation can have at most 10 arguments"}
    mock.post("/scenarios/4/arguments").respond(409, json=detail)
    with pytest.raises(api.Conflict) as caught:
        api.create_argument(4, "One more", "BACKUP")
    assert str(caught.value) == (
        "A negotiation can have at most 10 arguments. Delete one to add another."
    )


def test_unknown_argument_is_explained(mock) -> None:
    mock.patch("/arguments/99").respond(404, json={"detail": "Argument 99 not found"})
    with pytest.raises(api.NotFound) as caught:
        api.update_argument(99, {"text": "x"})
    assert str(caught.value) == "That argument no longer exists. Reload the page."


def test_summary_is_read_as_the_backend_sends_it(mock) -> None:
    data = {"tries": 2, "ready_steps": 3, "steps": {"goal": True}}
    mock.get("/scenarios/4/summary").respond(200, json=data)
    assert api.get_summary(4) == data


# --- dates (the page may not import datetime itself) ---


def test_to_utc_iso_converts_from_the_viewers_zone() -> None:
    day, at = date(2026, 12, 3), time(10, 0)
    assert api.to_utc_iso(day, at, "Asia/Jerusalem") == "2026-12-03T08:00:00Z"
    assert api.to_utc_iso(day, at, None) == "2026-12-03T10:00:00Z"
    assert api.to_utc_iso(day, at, "Not/AZone") == "2026-12-03T10:00:00Z"


def test_local_time_and_days_until() -> None:
    local = api.local_time("2026-12-03T08:00:00Z", "Asia/Jerusalem")
    assert (local.hour, local.minute) == (10, 0)
    today = api.now(None).strftime("%Y-%m-%dT23:59:00Z")
    assert api.days_until(today, None) == 0


# --- R5: labels, the item check, "Did you mean", the profile, avatars ---


def test_check_item_posts_exactly_the_item(mock) -> None:
    route = mock.post("/items/check").respond(200, json={"ok": True})
    item = {
        "name": "Coaching",
        "unit": "CUSTOM",
        "unit_label": "sessions",
        "direction": "MORE",
        "start_value": 2.0,
        "target_value": 6.0,
        "walk_away_value": 3.0,
    }
    api.check_item(item)
    assert body(route) == item


def test_check_item_422_keeps_the_backends_sentence(mock) -> None:
    sentence = "Your floor should be between what you have now (2) and your target (6)."
    mock.post("/items/check").respond(
        422,
        json={
            "detail": [{"loc": ["body"], "msg": sentence, "type": "floor_out_of_range"}]
        },
    )
    with pytest.raises(api.InvalidInput) as caught:
        api.check_item({"name": "x", "unit": "COUNT", "direction": "MORE"})
    assert api.check_sentence(caught.value.detail[0]) == sentence
    field = {"loc": ["body", "name"], "msg": "String should have at most 60 characters"}
    assert api.check_sentence(field) == (
        "Item name: String should have at most 60 characters."
    )


def test_kind_label_is_sent_only_for_other(mock) -> None:
    route = mock.post("/scenarios").respond(201, json=SCENARIO)
    args = {"title": "T", "counterpart": "c", "difficulty": "EASY", "items": []}
    api.create_scenario(kind="OTHER", kind_label="Lease", **args)
    assert body(route)["kind_label"] == "Lease"
    api.create_scenario(kind="PURCHASE", kind_label="ignored", **args)
    assert "kind_label" not in body(route)


@pytest.mark.parametrize(
    ("typed", "candidates", "expected"),
    [
        ("Flat shre", ["Flat share", "Purchase"], "Flat share"),
        ("purchse", ["Job terms", "Purchase", "Freelance"], "Purchase"),
        ("FLAT SHARE", ["Flat share"], None),  # equal ignoring case: not a near miss
        ("Lease", ["Purchase", "Flat share"], None),  # nothing close enough
        ("Hourz", ["Hours", "Days"], "Hours"),
    ],
)
def test_closest_label(typed, candidates, expected) -> None:
    assert api.closest_label(typed, candidates) == expected


def test_profile_calls_send_exactly_their_fields(mock) -> None:
    profile = {"display_name": "Roni", "avatar": "preset-2", "updated_at": "x"}
    patch = mock.patch("/profile").respond(200, json=profile)
    api.update_profile({"display_name": "Roni", "avatar": "preset-2"})
    assert body(patch) == {"display_name": "Roni", "avatar": "preset-2"}
    with pytest.raises(ValueError):
        api.update_profile({"email": "x"})
    post = mock.post("/profile/images").respond(201, json={"id": 4, "created_at": "x"})
    assert api.add_profile_image("me.png", b"\x89PNG\r\n\x1a\n", "image/png") == {
        "id": 4,
        "created_at": "x",
    }
    sent = post.calls.last.request
    assert sent.headers["content-type"].startswith("multipart/form-data")
    assert b'name="file"; filename="me.png"' in sent.content


def test_a_missing_picture_is_none(mock) -> None:
    mock.get("/profile/images/3").respond(404, json={"detail": "Picture 3 not found"})
    assert api.get_profile_image(3) is None


def test_a_damaged_picture_is_none(mock) -> None:
    # The right first bytes, but not an image: shown, it would raise.
    mock.get("/profile/images/3").respond(200, content=b"\x89PNG\r\n\x1a\n" + b"0" * 9)
    assert api.get_profile_image(3) is None


def test_picture_calls(mock) -> None:
    listed = mock.get("/profile/images").respond(
        200, json=[{"id": 2, "created_at": "x"}]
    )
    assert api.list_profile_images() == [{"id": 2, "created_at": "x"}]
    assert listed.called
    gone = mock.delete("/profile/images/2").respond(204)
    api.delete_profile_image(2)
    assert gone.calls.last.request.content == b""
    assert (api.image_avatar(5), api.image_id_of("image:5")) == ("image:5", 5)
    assert api.image_id_of("preset-3") is None
    assert api.image_id_of("image:x") is None


def test_the_thirteenth_picture_is_explained(mock) -> None:
    mock.post("/profile/images").respond(
        409, json={"detail": "A profile can have at most 12 pictures"}
    )
    with pytest.raises(api.Conflict) as caught:
        api.add_profile_image("me.png", b"\x89PNG", "image/png")
    assert str(caught.value) == (
        "You can keep at most 12 pictures. Remove one to add another."
    )


def test_a_picture_too_large_names_the_uploader(mock) -> None:
    detail = [
        {
            "loc": ["body", "file"],
            "msg": "That image is larger than 300 KB. Pick a smaller one.",
            "type": "avatar_too_large",
        }
    ]
    mock.post("/profile/images").respond(422, json={"detail": detail})
    with pytest.raises(api.InvalidInput) as caught:
        api.add_profile_image("big.png", b"\x89PNG", "image/png")
    assert str(caught.value) == (
        "Add a picture: That image is larger than 300 KB. Pick a smaller one."
    )


# --- R8: the draft and the copy ---


def test_draft_calls_send_exactly_their_bodies(mock) -> None:
    state = {"step": "title", "log": []}
    put = mock.put("/draft").respond(200, json={"state": state, "updated_at": "x"})
    api.save_draft(state)
    assert body(put) == {"state": state}
    mock.get("/draft").respond(200, json={"state": state, "updated_at": "x"})
    assert api.get_draft() == state
    gone = mock.delete("/draft").respond(204)
    api.delete_draft()
    assert gone.calls.last.request.content == b""


def test_no_draft_is_none_and_deleting_none_is_fine(mock) -> None:
    mock.get("/draft").respond(404, json={"detail": "There is no draft"})
    mock.delete("/draft").respond(404, json={"detail": "There is no draft"})
    assert api.get_draft() is None
    api.delete_draft()  # nothing to delete is not an error


def test_draft_size_counts_compact_utf8_bytes() -> None:
    assert api.draft_size({"a": "é"}) == len('{"a":"é"}'.encode())
    assert api.MAX_DRAFT_BYTES == 20 * 1024


def test_fit_draft_leaves_out_the_oldest_undo_snapshots() -> None:
    old, new = {"n": "x" * 15000}, {"n": "y" * 6000}  # 21 KB together
    state = {"log": ["kept"], "history": [old, new]}
    fitted = api.fit_draft(state)
    assert fitted == {"log": ["kept"], "history": [new]}
    assert state["history"] == [old, new]  # the set-up itself is unchanged
    small = {"log": [], "history": [new]}
    assert api.fit_draft(small) == small
    assert api.fit_draft({"log": ["z" * 30000], "history": [new]}) is None


def test_copy_posts_exactly_the_difficulty(mock) -> None:
    route = mock.post("/scenarios/4/copy").respond(201, json=SCENARIO)
    assert api.copy_scenario(4, "HARD") == SCENARIO
    assert body(route) == {"difficulty": "HARD"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("the client", "C"),
        ("my manager", "M"),
        ("Dana Levi", "DL"),
        ("Dana Levi Cohen", "DL"),
        ("the", "T"),  # one word is kept even when it is an article
        ("", "?"),
    ],
)
def test_initials(text, expected) -> None:
    assert api.initials(text) == expected


def test_initials_avatar_holds_only_letters_from_the_text() -> None:
    svg = api.initials_avatar("<b> &x", api.PEACH)
    assert ">BX</text>" in svg  # markup in the name never reaches the SVG
    assert "<b>" not in svg


# --- R7: saved labels, data: URIs, no difficulty ---


def test_save_label_posts_exactly_kind_and_text(mock) -> None:
    route = mock.post("/labels").respond(
        201, json={"id": 1, "kind": "unit", "text": "sessions", "created_at": "x"}
    )
    assert api.save_label("unit", "sessions")["id"] == 1
    assert body(route) == {"kind": "unit", "text": "sessions"}


def test_create_scenario_leaves_out_difficulty_unless_given(mock) -> None:
    route = mock.post("/scenarios").respond(201, json=SCENARIO)
    api.create_scenario(title="T", counterpart="c", kind="PURCHASE", items=[])
    assert "difficulty" not in body(route)


def test_image_uri() -> None:
    assert (
        api.image_uri("/app/static/avatars/coach.png")
        == "/app/static/avatars/coach.png"
    )
    assert api.image_uri(b"\x89PNG\r\n\x1a\nxx").startswith("data:image/png;base64,")
    assert api.image_uri(b"\xff\xd8\xffxx").startswith("data:image/jpeg;base64,")
    svg = api.image_uri(api.default_avatar("Roni"))
    assert svg.startswith("data:image/svg+xml;base64,")
