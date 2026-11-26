"""The negotiation page in-process (AppTest) against a faked backend (respx).

Names, keys and sentences come from the UI contract in CLAUDE.md.

Dialogs: AppTest reruns the whole script, so the page keeps each dialog open
with a flag in st.session_state; the tests rely on that.
"""

import base64
import json
import re

import httpx
import pytest
from conftest import (
    BASE,
    ITEM_NAMES,
    SALARY,
    SCENARIO,
    VACATION,
    argument,
    attempt,
    button_labelled,
    count_text,
    has_text,
    htmls,
    index_of,
    outcome_row,
    round_,
    run_app,
    shown,
    summary,
    texts,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64  # the right first bytes, not an image
REAL_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNwL48HAAIm"
    "AR5HVCqSAAAAAElFTkSuQmCC"
)


def body(route) -> dict:
    return json.loads(route.calls.last.request.content)


# --- loading and errors ---


def test_empty_overview(backend) -> None:
    backend.scenarios = []
    at = run_app()
    assert not at.exception
    assert has_text(at, "No negotiations yet. Start with New negotiation.")


def test_backend_down_shows_the_next_step_and_no_traceback(mock) -> None:
    mock.route().mock(side_effect=httpx.ConnectError("refused"))
    at = run_app()
    assert not at.exception  # a traceback in the browser is a bug
    assert has_text(
        at, f"Can't reach the backend at {BASE}. Start it, then reload this page."
    )


def test_sidebar_shows_ready_steps_from_the_summary(backend) -> None:
    backend.summaries[4] = summary(
        steps={"date_set": True, "arguments": True, "practised": True}
    )
    at = run_app()
    assert not at.exception
    assert has_text(at, "no date · 3 of 4 ready")
    assert not has_text(at, "Practice mode: offers change on a preset schedule.")


# --- the set-up chat ---

Q1 = (
    "Let's set this up together. What are you negotiating? Give it a short "
    "name, like 'Raise talk' or 'Tutoring price'."
)
Q2 = "Who's on the other side?"
Q3 = "What kind of negotiation is it?"
Q4 = (
    "What exactly are you trying to agree on? For example a price, a salary, "
    "an hourly rate, days off."
)
Q5 = "What kind of number is it?"
Q6 = "Is a higher number better for you?"
Q7 = "What is it now?"
Q8 = "And the number you're aiming for?"
Q9 = "One more, and it's the one most people skip: what's the least you'd accept?"
Q10 = "Anything else on the table?"
Q11 = "When is the real conversation?"
FLOOR_CAPTION = "Your floor stays private. You'll see it on the track while you talk."


def say(at, text: str) -> None:
    at.chat_input(key="setup_input").set_value(text).run()
    assert not at.exception


def pick(at, key: str, value) -> None:
    at.button_group(key=key).set_value(value).run()
    assert not at.exception


def set_up_rent(at, start: str = "5,200", floor: str = "5k") -> None:
    """Answer every question for one item, with no date."""
    say(at, "Rent renewal")
    say(at, "the landlord")
    pick(at, "setup_kind_1", "PURCHASE")
    say(at, "Monthly rent")
    pick(at, "setup_unit_1", "CURRENCY")
    pick(at, "setup_direction_1", "LESS")
    say(at, start)
    say(at, "4800")
    say(at, floor)
    pick(at, "setup_more_1", "DONE")
    pick(at, "setup_no_date", "No date yet")


def test_setup_asks_one_question_at_a_time_in_order(backend) -> None:
    at = run_app(new=1)
    assert not at.exception
    assert has_text(at, Q1)
    assert not has_text(at, Q2)
    set_up_rent(at)
    positions = [
        index_of(at, q) for q in (Q1, Q2, Q3, Q4, Q5, Q6, Q7, Q8, Q9, Q10, Q11)
    ]
    assert positions == sorted(positions), texts(at)
    assert has_text(at, FLOOR_CAPTION)
    # The answers are shown back, and the draft card is ready.
    for answer in (
        "Rent renewal",
        "the landlord",
        "Purchase",
        "Money (a price, a salary)",
        "Lower is better (like a price you pay)",
        "5,200",
    ):
        assert has_text(at, answer)
    assert at.button(key="setup_create").label == "Create and start practising"


def test_setup_reasks_when_the_answer_is_not_a_number(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    say(at, "the landlord")
    pick(at, "setup_kind_1", "PURCHASE")
    say(at, "Monthly rent")
    pick(at, "setup_unit_1", "CURRENCY")
    pick(at, "setup_direction_1", "LESS")
    say(at, "about *five* grand")
    # The typed text is shown back as written (plain() keeps the stars literal).
    assert has_text(
        at,
        "'about *five* grand' isn't a number. Type the amount as digits, "
        "like 18,000 or 18k.",
    )
    assert count_text(at, Q7) == 2  # asked again
    assert not has_text(at, Q8)
    say(at, "5200")
    assert has_text(at, Q8)


@pytest.mark.parametrize(
    ("typed", "value"), [("18k", 18000.0), ("18,000", 18000.0), ("1.5k", 1500.0)]
)
def test_setup_reads_numbers_like_18k(backend, mock, typed, value) -> None:
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    set_up_rent(at, start=typed, floor=typed)
    at.button(key="setup_create").click().run()
    assert not at.exception
    sent = body(post)["items"][0]
    assert sent["start_value"] == value
    assert sent["walk_away_value"] == value


def test_setup_posts_exactly_the_scenario_json(backend, mock) -> None:
    created = {**SCENARIO, "id": 5, "title": "Rent renewal"}
    backend.scenarios.append(created)
    post = mock.post("/scenarios").respond(201, json=created)
    at = run_app(new=1)
    set_up_rent(at)
    at.button(key="setup_create").click().run()

    assert not at.exception
    assert post.call_count == 1
    assert body(post) == {
        "title": "Rent renewal",
        "kind": "PURCHASE",
        "counterpart": "the landlord",
        "items": [
            {
                "name": "Monthly rent",
                "unit": "CURRENCY",
                "direction": "LESS",
                "start_value": 5200.0,
                "target_value": 4800.0,
                "walk_away_value": 5000.0,
            }
        ],
    }
    assert has_text(at, "Created “Rent renewal”.")


def test_a_422_is_said_in_words_and_the_setup_goes_back(backend, mock) -> None:
    detail = [
        {
            "loc": ["body", "items", 0],
            "msg": "Your floor should be between what you have now (5,200) "
            "and your target (4,800).",
            "type": "floor_out_of_range",
        }
    ]
    post = mock.post("/scenarios").respond(422, json={"detail": detail})
    at = run_app(new=1)
    set_up_rent(at)
    at.button(key="setup_create").click().run()

    assert not at.exception
    assert has_text(
        at,
        "Item 1: Your floor should be between what you have now (5,200) and your "
        "target (4,800). Let's fix that.",
    )
    assert count_text(at, Q9) == 2  # back to the floor question
    say(at, "5,100")
    assert at.button(key="setup_create")  # straight back to the draft
    post.respond(201, json=SCENARIO)
    at.button(key="setup_create").click().run()
    assert body(post)["items"][0]["walk_away_value"] == 5100.0


# --- the room ---


def test_room_steps_come_from_summary_steps(backend) -> None:
    # The scenario has arguments, but the backend says the step is not done:
    # the page shows what the backend says.
    backend.arguments[4] = [argument(31, "I have data.")]
    backend.summaries[4] = summary(tries=2, steps={"practised": True}, argument_count=1)
    at = run_app(scenario=4)
    assert not at.exception
    for words in (
        "Set a date",
        "Add talking points",
        "Send a practice message",
        "Reach a deal you can accept",
    ):
        assert has_text(at, words)
    # The first not-done step (no date yet) carries "Now".
    now = index_of(at, "Now")
    assert now < index_of(at, "Set a date")
    assert has_text(at, "1 of 4 ready")


def test_arguments_empty_state(backend) -> None:
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(
        at,
        "No arguments yet. Write the two or three things you most want them to hear.",
    )


def test_add_argument_saves_without_asking_for_priority(backend, mock) -> None:
    post = mock.post("/scenarios/4/arguments").respond(
        201, json=argument(31, "I have data.", "BACKUP")
    )
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    at.button(key="add_argument_4").click().run()
    at.text_area(key="new_argument_text_4").set_value("I have data.")
    button_labelled(at, "Add argument", "new_argument_4").click().run()

    assert not at.exception
    assert body(post) == {"text": "I have data.", "priority": "BACKUP"}
    assert has_text(at, "Argument added to your practice replies.")


def test_edit_argument_patches_only_what_changed(backend, mock) -> None:
    backend.arguments[4] = [argument(31, "Old text", "BACKUP")]
    patch = mock.patch("/arguments/31").respond(
        200, json=argument(31, "New text", "BACKUP")
    )
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    at.text_area(key="edit_argument_text_31").set_value("New text")
    button_labelled(at, "Save", "edit_argument_31").click().run()

    assert not at.exception
    assert body(patch) == {"text": "New text"}
    assert has_text(at, "Argument saved.")


def test_delete_argument(backend, mock) -> None:
    backend.arguments[4] = [argument(31, "Gone soon")]
    delete = mock.delete("/arguments/31").respond(204)
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    at.button(key="delete_argument_31").click().run()
    assert delete.call_count == 0
    at.button(key="cancel_delete_argument").click().run()
    assert delete.call_count == 0
    at.button(key="delete_argument_31").click().run()
    at.button(key="confirm_delete_argument").click().run()

    assert not at.exception
    assert delete.call_count == 1
    assert delete.calls.last.request.content == b""
    assert has_text(at, "Argument deleted.")


@pytest.mark.parametrize("tries", [0, 1])
def test_edit_locks_kind_difficulty_and_items_once_tries_exist(backend, tries):
    backend.summaries[4] = summary(tries=tries)
    at = run_app(scenario=4)
    at.button(key="edit_4").click().run()
    assert not at.exception
    locked = tries > 0
    assert at.selectbox(key="edit_kind_4").disabled is locked
    assert at.selectbox(key="edit_difficulty_4").disabled is locked
    assert at.text_input(key="edit_item_1_name_4").disabled is locked
    assert at.text_input(key="edit_title_4").disabled is False  # always editable
    assert (
        has_text(
            at,
            "The negotiation type, difficulty and numbers are locked because past "
            "tries used those settings. Make an editable copy to change them.",
        )
        is locked
    )
    assert any(b.key == "edit_copy_4" for b in at.button) is locked


def test_editable_copy_opens_the_editor_with_unlocked_terms(backend, mock) -> None:
    backend.summaries[4] = summary(tries=1)
    copy = {**SCENARIO, "id": 8, "title": "Salary review (Medium)"}
    route = mock.post("/scenarios/4/copy").mock(
        side_effect=lambda request: (
            backend.scenarios.insert(0, copy) or httpx.Response(201, json=copy)
        )
    )
    at = run_app(scenario=4)
    at.button(key="edit_4").click().run()
    at.button(key="edit_copy_4").click().run()
    assert not at.exception
    assert body(route) == {"difficulty": "MEDIUM"}
    assert at.query_params["scenario"] == "8"
    assert not at.selectbox(key="edit_kind_8").disabled
    assert not at.selectbox(key="edit_difficulty_8").disabled
    assert not at.number_input(key="edit_item_1_target_value_8").disabled


def test_edit_sends_only_the_changed_fields(backend, mock) -> None:
    backend.summaries[4] = summary(tries=1)
    patch = mock.patch("/scenarios/4").respond(
        200, json={**SCENARIO, "counterpart": "Director"}
    )
    at = run_app(scenario=4)
    at.button(key="edit_4").click().run()
    at.text_input(key="edit_counterpart_4").set_value("Director")
    button_labelled(at, "Save changes").click().run()
    assert not at.exception
    assert body(patch) == {"counterpart": "Director"}


# --- the practice chat ---


@pytest.fixture
def chat(backend):
    """Try 1 (id 12), ACTIVE, two rounds: salary moved +380, vacation did not."""
    backend.attempts = [
        attempt(
            12,
            [
                round_(201, 12, 1, "Hello.", offers=(18000.0, 12.0)),
                round_(202, 12, 2, "More please.", offers=(18380.0, 12.0)),
            ],
        )
    ]
    return backend


def test_track_shows_the_change_this_round(chat) -> None:
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, "+380 this round")
    assert has_text(at, "no move yet")
    assert has_text(at, "2 of 2 offers are below your floor.")
    assert has_text(at, "They moved on 1 of 2 items this round.")
    assert has_text(at, "Monthly salary +380")  # the chip under their reply
    assert has_text(at, "Vacation days, no move")


def test_first_round_shows_no_move_yet(backend) -> None:
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12)
    assert not at.exception
    assert count_text(at, "no move yet") == 2
    assert not has_text(at, "this round.")


@pytest.mark.parametrize(
    ("rounds_used", "round_shown", "caption"),
    [
        (6, "Round 7", "End whenever you're ready"),
        (7, "Round 8", "3 rounds left"),
        (9, "Round 10", "1 round left"),
    ],
)
def test_rounds_left_from_round_8(backend, rounds_used, round_shown, caption) -> None:
    rounds = [round_(300 + n, 12, n, f"m{n}") for n in range(1, rounds_used + 1)]
    backend.attempts = [attempt(12, rounds)]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, round_shown)
    assert has_text(at, caption)


def test_ten_rounds_replace_the_input(backend) -> None:
    rounds = [round_(300 + n, 12, n, f"m{n}") for n in range(1, 11)]
    backend.attempts = [attempt(12, rounds)]
    at = run_app(attempt=12)
    assert has_text(at, "That's 10 rounds. Accept the offer or walk away.")
    assert len(at.chat_input) == 0


def test_arguments_are_pills_lead_first_and_send_their_text(chat, mock) -> None:
    chat.arguments[4] = [  # the backend's order: LEAD first
        argument(31, "Led the hosting migration.", "LEAD", 2),
        argument(32, "Mentored two new hires.", "BACKUP", 1),
    ]
    post = mock.post("/attempts/12/rounds").respond(
        201, json=round_(203, 12, 3, "Led the hosting migration.")
    )
    at = run_app(attempt=12)
    pills = at.button_group(key="argument_pick_12_2")
    assert pills.label == "Send one of your arguments"
    assert [p.replace("\\", "") for p in pills.options] == [
        "Led the hosting migration.",
        "Mentored two new hires.",
    ]
    pills.set_value(0).run()
    assert not at.exception
    assert body(post) == {"user_message": "Led the hosting migration."}


def test_sending_a_message_posts_exactly_the_message(chat, mock) -> None:
    post = mock.post("/attempts/12/rounds").respond(
        201, json=round_(203, 12, 3, "Can we talk about 20,000?")
    )
    at = run_app(attempt=12)
    at.chat_input(key="reply_12").set_value("Can we talk about 20,000?").run()
    assert not at.exception
    assert body(post) == {"user_message": "Can we talk about 20,000?"}


def test_a_lost_reply_says_the_message_may_have_been_saved(chat, mock) -> None:
    mock.post("/attempts/12/rounds").mock(side_effect=httpx.ReadTimeout("slow"))
    at = run_app(attempt=12)
    at.chat_input(key="reply_12").set_value("Can we talk about 20,000?").run()
    assert not at.exception
    assert has_text(
        at,
        "Your message may have been saved. Reload the page to check before "
        "sending it again.",
    )


def test_a_failed_send_shows_the_unsent_text_back(chat, mock) -> None:
    mock.post("/attempts/12/rounds").respond(500)
    at = run_app(attempt=12)
    at.chat_input(key="reply_12").set_value("Can we talk about 20,000?").run()
    assert not at.exception
    unsent = at.text_area(key="unsent_12")
    assert unsent.label == "Your unsent message"
    assert unsent.value == "Can we talk about 20,000?"


def test_fork_posts_exactly_from_round_and_message(chat, mock) -> None:
    new_try = attempt(
        15, [round_(205, 15, 1, "A bolder hello.")], parent=12, forked_at=1
    )
    chat.attempts.append(new_try)
    post = mock.post("/attempts/12/fork").respond(201, json=new_try)
    at = run_app(attempt=12)
    at.button(key="branch_201").click().run()
    assert has_text(at, "Your new answer for round 1")
    at.text_area(key="fork_text_201").set_value("A bolder hello.")
    at.button(key="fork_submit_201").click().run()
    assert not at.exception
    assert body(post) == {"from_round": 1, "user_message": "A bolder hello."}


@pytest.mark.parametrize(
    ("key", "outcome"), [("accept_12", "DEAL"), ("walk_12", "NO_DEAL")]
)
def test_closing_posts_exactly_the_outcome(chat, mock, key, outcome) -> None:
    post = mock.post("/attempts/12/close").respond(
        200, json=attempt(12, [], status=outcome)
    )
    at = run_app(attempt=12)
    at.button(key=key).click().run()
    assert not at.exception
    assert body(post) == {"outcome": outcome}


# --- the outcome and the reveal ---


def closed(attempt_id: int, salary: float, parent=None, forked_at=None, rounds=3):
    rows = [
        round_(400 + attempt_id * 10 + n, attempt_id, n, f"m{n}")
        for n in range(1, rounds + 1)
    ]
    return attempt(attempt_id, rows, status="DEAL", parent=parent, forked_at=forked_at)


def outcome_for(salary: float) -> list[dict]:
    return [
        outcome_row(SALARY, salary, 19940.0, "LEFT_ON_TABLE"),
        outcome_row(VACATION, 16.0, 16.0, "MAXED_OUT"),
    ]


def reveal_labels(at) -> list[str]:
    return [h for h in htmls(at) if "their line" in h]


@pytest.mark.parametrize(
    ("parent_status", "shows_parent"),
    [("DEAL", True), ("NO_DEAL", False), ("ACTIVE", False), (None, False)],
)
def test_reveal_shows_the_parent_only_for_a_fork_whose_parent_is_closed(
    backend, parent_status, shows_parent
) -> None:
    """A NO_DEAL parent is closed but agreed nothing, so it has no value to show."""
    if parent_status is None:  # not a fork
        backend.attempts = [closed(11, 19200.0)]
        backend.outcomes[11] = outcome_for(19200.0)
        open_id = 11
    else:
        if parent_status == "ACTIVE":
            parent = attempt(11, [round_(501, 11, 1, "m1")])
        elif parent_status == "NO_DEAL":
            parent = attempt(11, [round_(501, 11, 1, "m1")], status="NO_DEAL")
            backend.outcomes[11] = [
                outcome_row(SALARY, None, 19940.0, "NO_DEAL"),
                outcome_row(VACATION, None, 16.0, "NO_DEAL"),
            ]
        else:
            parent = closed(11, 18800.0)
            backend.outcomes[11] = outcome_for(18800.0)
        backend.attempts = [parent, closed(12, 20000.0, parent=11, forked_at=1)]
        backend.outcomes[12] = outcome_for(20000.0)
        open_id = 12
    at = run_app(attempt=open_id)
    assert not at.exception
    assert has_text(at, "Revealed: where their line was")
    bars = reveal_labels(at)
    assert bars
    assert any("Try 1 at 18,800" in b for b in bars) is shows_parent
    assert ("Try 1 at" in " ".join(bars)) is shows_parent


def test_outcome_headline_sentence_and_tree(backend) -> None:
    backend.attempts = [closed(11, 19200.0)]
    backend.outcomes[11] = outcome_for(19200.0)
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, "Try 1 · Deal after 3 rounds")
    assert has_text(at, "You closed at 19,200.")
    assert has_text(at, "2 of 2 items closed above your floor.")
    assert has_text(at, "Got all they could give")
    assert has_text(at, "Left 740 on the table")
    assert has_text(at, "you're here")


@pytest.fixture
def deleting_try(backend):
    backend.attempts = [closed(11, 19200.0)]
    backend.outcomes[11] = outcome_for(19200.0)
    return backend


def test_cancelling_attempt_deletion_keeps_it(deleting_try, mock) -> None:
    route = mock.delete("/attempts/11").respond(204)
    at = run_app(attempt=11)
    at.button(key="delete_attempt_11").click().run()
    assert route.call_count == 0
    assert has_text(
        at, "including its conversation and outcome. This cannot be undone."
    )
    at.button(key="cancel_delete_attempt").click().run()
    assert not at.exception
    assert route.call_count == 0
    assert at.query_params["attempt"] == "11"
    assert has_text(at, "You closed at 19,200.")
    assert not any(b.key == "confirm_delete_attempt" for b in at.button)


def test_confirming_attempt_deletion_returns_to_its_room(deleting_try, mock) -> None:
    def remove(_: httpx.Request) -> httpx.Response:
        deleting_try.attempts.clear()
        return httpx.Response(204)

    route = mock.delete("/attempts/11").mock(side_effect=remove)
    at = run_app(attempt=11)
    at.button(key="delete_attempt_11").click().run()
    assert route.call_count == 0
    at.button(key="confirm_delete_attempt").click().run()
    assert not at.exception
    assert route.call_count == 1
    assert route.calls.last.request.content == b""
    assert at.query_params["scenario"] == "4"
    assert "attempt" not in at.query_params
    assert has_text(at, "Deleted Try 1.")


def test_attempt_deletion_conflict_keeps_the_outcome_and_shows_error(
    deleting_try, mock
) -> None:
    route = mock.delete("/attempts/11").respond(409, json={"detail": "Try has forks."})
    at = run_app(attempt=11)
    at.button(key="delete_attempt_11").click().run()
    at.button(key="confirm_delete_attempt").click().run()
    assert not at.exception
    assert route.call_count == 1
    assert at.query_params["attempt"] == "11"
    assert has_text(at, "Delete the tries branched from this one first.")
    assert not has_text(at, "Deleted Try 1.")
    at.button(key="cancel_delete_attempt").click().run()
    assert route.call_count == 1
    assert has_text(at, "You closed at 19,200.")


# --- no user or backend text inside the bars' HTML ---


def test_no_item_name_inside_any_bar(backend) -> None:
    backend.summaries[4] = summary(
        best=[
            {"item_id": 9, "value": 18800.0, "above_floor": False},
            {"item_id": 10, "value": None, "above_floor": None},
        ]
    )
    backend.attempts = [
        attempt(12, [round_(201, 12, 1, "Hello."), round_(202, 12, 2, "More.")]),
        closed(11, 19200.0),
    ]
    backend.outcomes[11] = outcome_for(19200.0)
    pages = [{}, {"scenario": 4}, {"attempt": 12}, {"attempt": 11}]
    seen = 0
    for query in pages:
        at = run_app(**query)
        assert not at.exception, query
        for html in htmls(at):
            seen += 1
            for name in [*ITEM_NAMES, SCENARIO["title"], SCENARIO["counterpart"]]:
                assert name not in html, (query, name)
    assert seen >= 8  # the overview bar and ring, the numbers, the track, the reveal


# --- the tries tree ("See all and compare", and under the outcome) ---


def test_tries_tree_order_and_what_a_fork_tried_instead(backend) -> None:
    """Try 1 (11) closed; Try 2 (12) active; Try 3 (13) forked from Try 1 at
    round 2 with a new message; Try 4 (14) forked from Try 3 with the same one."""
    backend.attempts = [
        closed(11, 19200.0),
        attempt(12, [round_(601, 12, 1, "Hello.")]),
        attempt(
            13,
            [round_(602, 13, 1, "m1"), round_(603, 13, 2, "A bolder ask.")],
            parent=11,
            forked_at=2,
        ),
        attempt(14, [round_(604, 14, 1, "m1")], parent=13, forked_at=1),
    ]
    backend.outcomes[11] = outcome_for(19200.0)
    at = run_app(scenario=4, view="tries")
    assert not at.exception
    headers = [
        "Try 1 · Deal · 3 rounds",
        "Try 3 · In progress · round 3",
        "Try 4 · In progress · round 2",
        "Try 2 · In progress · round 2",
    ]
    positions = [index_of(at, h) for h in headers]
    assert positions == sorted(positions), texts(at)
    assert index_of(at, "from Try 1, round 2") < index_of(at, "A bolder ask.")
    assert count_text(at, "You tried instead:") == 1  # Try 4 repeats its parent
    assert has_text(at, "from Try 3, round 1")
    assert not has_text(at, "you're here")  # only on an outcome screen


def test_only_closed_tries_call_outcome(backend) -> None:
    backend.attempts = [closed(11, 19200.0), attempt(12, [round_(601, 12, 1, "x")])]
    backend.outcomes[11] = outcome_for(19200.0)
    at = run_app(scenario=4, view="tries")
    assert not at.exception
    assert backend.outcome_calls() == [11]
    assert has_text(at, "Monthly salary 19,200")


# --- R8: no floating labels: bars hold no text, words are a legend row ---

TAG = re.compile(r"<[^>]+>")


def uncolor(text: str) -> str:
    """Markdown color directives removed: ":green[x]" -> "x"."""
    return re.sub(r":(green|violet|gray|orange)\[(.*?)\]", r"\2", text)


def captions(at) -> list[str]:
    """Every caption as the browser shows its words (colors removed)."""
    return [uncolor(shown(c.value)) for c in at.caption]


def custom_scenario() -> dict:
    """A custom unit whose label looks like markup: it must never reach HTML."""
    sessions = {
        **SALARY,
        "unit": "CUSTOM",
        "unit_label": "<b>sessions",
        "start_value": 2.0,
        "target_value": 6.0,
        "walk_away_value": 3.0,
    }
    return {**SCENARIO, "items": [sessions, VACATION]}


def test_no_bar_holds_any_text(backend) -> None:
    backend.scenarios = [custom_scenario()]
    backend.summaries[4] = summary(
        best=[
            {"item_id": 9, "value": 4.0, "above_floor": True},
            {"item_id": 10, "value": None, "above_floor": None},
        ]
    )
    backend.attempts = [
        attempt(12, [round_(201, 12, 1, "Hello.", (3.0, 12.0))]),
        closed(11, 4.0),
        closed(13, 5.0, parent=11, forked_at=1),
    ]
    custom = custom_scenario()["items"][0]
    backend.outcomes[11] = [
        outcome_row(custom, 4.0, 5.0, "LEFT_ON_TABLE"),
        outcome_row(VACATION, 16.0, 16.0, "MAXED_OUT"),
    ]
    backend.outcomes[13] = [
        outcome_row(custom, 5.0, 5.0, "MAXED_OUT"),
        outcome_row(VACATION, 16.0, 16.0, "MAXED_OUT"),
    ]
    seen = 0
    for query in ({}, {"scenario": 4}, {"attempt": 12}, {"attempt": 13}):
        at = run_app(**query)
        assert not at.exception, query
        page = bars(at)
        for html in page:
            seen += 1
            assert TAG.sub("", html).strip() == "", (query, html)
            assert "sessions" not in html  # the custom label stays out of HTML
        assert any('aria-label="Now 2, your floor 3, target 6' in h for h in page)
    assert seen >= 6


def test_the_reveal_legend_lists_every_mark_in_order(backend) -> None:
    backend.attempts = [closed(11, 19200.0)]
    backend.outcomes[11] = outcome_for(19200.0)
    at = run_app(attempt=11)
    assert not at.exception
    assert (
        "▏Now 18,000 · ┆ Your floor 19,000 · ▏Target 21,000 · ▎Their line 19,940 "
        "· ● You closed at 19,200"
    ) in captions(at)


def test_the_overview_legend_names_the_best(backend) -> None:
    backend.summaries[4] = summary(
        best=[
            {"item_id": 9, "value": 18800.0, "above_floor": False},
            {"item_id": 10, "value": None, "above_floor": None},
        ]
    )
    at = run_app()
    assert any(
        c.startswith("▏Now 18,000 · ┆ Your floor 19,000 · ▏Target 21,000")
        and c.endswith("● Best 18,800")
        for c in captions(at)
    ), captions(at)


def test_your_numbers_has_ticks_and_no_legend(backend) -> None:
    at = run_app(scenario=4)
    assert not at.exception
    assert len(bars(at)) == 2
    assert not [c for c in captions(at) if "▏Now" in c]


# --- nothing to accept before the first offer (R3) ---


def test_before_the_first_round_only_walk_away_is_offered(backend) -> None:
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, "Waiting for their first offer")
    assert at.button(key="walk_12").label == "Walk away"
    assert not [b for b in at.button if b.key == "accept_12"]


# --- R5: every negotiation card opens the room as a whole ---

OTHER_SCENARIO = {**SCENARIO, "id": 7, "title": "Car *purchase*", "kind": "PURCHASE"}


def test_every_card_is_one_button_named_open_title(backend) -> None:
    backend.scenarios = [SCENARIO, OTHER_SCENARIO]  # 7 is next up (the newest)
    at = run_app()
    assert not at.exception
    names = {b.key: shown(b.label) for b in at.button if "open_room_" in (b.key or "")}
    assert names == {
        "open_room_7": "Open Car *purchase*",  # the stars stay literal
        "open_room_4": "Open Salary review",
    }
    assert not [b for b in at.button if shown(b.label) == "Open the room"]


@pytest.mark.parametrize("sid", [4, 7])
def test_clicking_a_card_opens_its_room(backend, sid) -> None:
    backend.scenarios = [SCENARIO, OTHER_SCENARIO]
    at = run_app()
    at.button(key=f"open_room_{sid}").click().run()
    assert not at.exception
    assert at.query_params["scenario"] == str(sid)
    assert has_text(at, "The negotiation room")


# --- R5: the steps and their why lines ---

STEP_WORDS = [
    ("Set a date", "Pick a date for the real conversation."),
    ("Add talking points", "Save something you want to say in practice."),
    ("Send a practice message", "Try an opening and see their reply."),
    ("Reach a deal you can accept", "Finish with terms that meet your limits."),
]


@pytest.mark.parametrize("query", [{}, {"scenario": 4}])
def test_steps_have_their_words_and_why_in_order(backend, query) -> None:
    backend.summaries[4] = summary(steps={"date_set": True, "practised": True})
    at = run_app(**query)
    assert not at.exception
    order = []
    for words, why in STEP_WORDS:
        order += [index_of(at, words), index_of(at, why)]
    assert order == sorted(order), texts(at)
    # Done steps say so in words, not only by color: two of four here.
    assert count_text(at, "Done") == 2


# --- R5: bars are display-only ---

CLASS = re.compile(r'class="([^"]*)"')
DOT = re.compile(r'class="bar-dot"[^>]*width:(\d+)px')


def bars(at) -> list[str]:
    return [h for h in htmls(at) if "bar-rail" in h]


def test_bars_have_ticks_and_at_most_one_small_dot(backend) -> None:
    backend.summaries[4] = summary(
        best=[
            {"item_id": 9, "value": 18800.0, "above_floor": False},
            {"item_id": 10, "value": None, "above_floor": None},
        ]
    )
    backend.attempts = [
        attempt(12, [round_(201, 12, 1, "Hello."), round_(202, 12, 2, "More.")]),
        closed(11, 19200.0),
        closed(13, 19400.0, parent=11, forked_at=1),
    ]
    backend.outcomes[11] = outcome_for(19200.0)
    backend.outcomes[13] = outcome_for(19400.0)
    allowed = {"bar-rail", "bar-fill", "bar-room", "bar-tick", "bar-dot"}
    seen = 0
    for query in ({}, {"scenario": 4}, {"attempt": 12}, {"attempt": 13}):
        at = run_app(**query)
        assert not at.exception, query
        for html in bars(at):
            seen += 1
            classes = set(" ".join(CLASS.findall(html)).split())
            assert classes <= allowed, (query, classes)
            assert not re.search(r"ring|handle|knob|thumb", html), query
            assert "box-shadow" not in html
            dots = DOT.findall(html)
            assert len(dots) <= 1, query
            assert all(size == "10" for size in dots)
            assert "bar-tick" in html
            if query == {"scenario": 4}:  # Your numbers: ticks only, no dot
                assert not dots
    assert seen >= 7


def test_your_numbers_says_how_to_change_them(backend) -> None:
    at = run_app(scenario=4)
    assert index_of(at, "Your numbers") < index_of(
        at, "Use Edit to change your numbers or make a copy."
    )


def test_a_forks_parent_is_a_tick_named_in_the_legend(backend) -> None:
    backend.attempts = [
        closed(11, 18800.0),
        closed(12, 20000.0, parent=11, forked_at=1),
    ]
    backend.outcomes[11] = outcome_for(18800.0)
    backend.outcomes[12] = outcome_for(20000.0)
    at = run_app(attempt=12)
    salary = bars(at)[0]
    assert "Try 1 at 18,800" in salary  # in the aria-label only
    assert len(DOT.findall(salary)) == 1  # only this try's value is a dot
    assert any("┆ Try 1 18,800" in c for c in captions(at))


# --- R5: Other… kinds and units, earlier labels, "Did you mean" ---


def to_kind(at) -> None:
    say(at, "Flat lease")
    say(at, "the landlord")


def rest_of_item(at, unit_key: str = "setup_unit_1") -> None:
    pick(at, unit_key, "CURRENCY")
    finish_item(at)


def finish_item(at) -> None:
    pick(at, "setup_direction_1", "LESS")
    say(at, "5200")
    say(at, "4800")
    say(at, "5000")
    pick(at, "setup_more_1", "DONE")
    pick(at, "setup_no_date", "No date yet")


def test_other_kind_asks_for_a_name_and_posts_it(backend, mock) -> None:
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    to_kind(at)
    kinds = at.button_group(key="setup_kind_1")
    assert [shown(o) for o in kinds.options][-1] == "Other…"
    pick(at, "setup_kind_1", "OTHER")
    assert has_text(at, "What would you call it?")
    assert not has_text(at, Q4)
    say(at, "Flat share")
    assert index_of(at, "What would you call it?") < index_of(at, Q4)
    say(at, "Monthly rent")
    rest_of_item(at)
    at.button(key="setup_create").click().run()
    assert not at.exception
    sent = body(post)
    assert (sent["kind"], sent["kind_label"]) == ("OTHER", "Flat share")
    assert "unit_label" not in sent["items"][0]  # only for CUSTOM


def test_other_unit_asks_what_it_is_measured_in(backend, mock) -> None:
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "PURCHASE")
    say(at, "Coaching")
    pick(at, "setup_unit_1", "CUSTOM")
    assert has_text(at, "What do you measure it in?")
    say(at, "sessions")
    assert has_text(at, Q6)
    finish_item(at)
    at.button(key="setup_create").click().run()
    item = body(post)["items"][0]
    assert (item["unit"], item["unit_label"]) == ("CUSTOM", "sessions")
    assert "kind_label" not in body(post)  # only for OTHER


def test_earlier_labels_are_pills_and_skip_the_question(backend, mock) -> None:
    backend.labels = {"kind_labels": ["Flat share"], "unit_labels": ["sessions"]}
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    to_kind(at)
    kinds = at.button_group(key="setup_kind_1")
    assert [shown(o) for o in kinds.options] == [
        "Job terms", "Purchase", "Freelance", "Flat share", "Other…",
    ]  # fmt: skip
    pick(at, "setup_kind_1", "label:Flat share")
    assert not has_text(at, "What would you call it?")
    say(at, "Coaching")
    units = at.button_group(key="setup_unit_1")
    assert "sessions" in [shown(o) for o in units.options]
    pick(at, "setup_unit_1", "label:sessions")
    assert not has_text(at, "What do you measure it in?")
    finish_item(at)
    at.button(key="setup_create").click().run()
    sent = body(post)
    assert (sent["kind"], sent["kind_label"]) == ("OTHER", "Flat share")
    assert (sent["items"][0]["unit"], sent["items"][0]["unit_label"]) == (
        "CUSTOM",
        "sessions",
    )


def near_miss(at) -> None:
    to_kind(at)
    pick(at, "setup_kind_1", "OTHER")
    say(at, "Flat shre")  # close to the earlier "Flat share"


def test_did_you_mean_appears_for_a_near_miss(backend) -> None:
    backend.labels = {"kind_labels": ["Flat share"], "unit_labels": []}
    at = run_app(new=1)
    near_miss(at)
    assert has_text(at, "Did you mean Flat share?")
    confirm = at.button_group(key="setup_confirm_kind_label_1")
    assert [shown(o) for o in confirm.options] == [
        "Yes, Flat share",
        "No, keep Flat shre",
    ]
    assert at.chat_input(key="setup_input").disabled
    assert not has_text(at, Q4)  # nothing saved until they answer


@pytest.mark.parametrize(
    ("choice", "kind", "label"),
    [
        ("No, keep Flat shre", "OTHER", "Flat shre"),
        ("Yes, Flat share", "OTHER", "Flat share"),
    ],
)
def test_did_you_mean_keeps_the_typed_text_on_no(backend, mock, choice, kind, label):
    backend.labels = {"kind_labels": ["Flat share"], "unit_labels": []}
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    near_miss(at)
    at.button_group(key="setup_confirm_kind_label_1").set_value(choice).run()
    assert has_text(at, Q4)
    say(at, "Monthly rent")
    rest_of_item(at)
    at.button(key="setup_create").click().run()
    assert (body(post)["kind"], body(post)["kind_label"]) == (kind, label)


def test_did_you_mean_a_built_in_word_picks_it(backend, mock) -> None:
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "OTHER")
    say(at, "Purchse")
    assert has_text(at, "Did you mean Purchase?")
    at.button_group(key="setup_confirm_kind_label_1").set_value("Yes, Purchase").run()
    say(at, "Monthly rent")
    rest_of_item(at)
    at.button(key="setup_create").click().run()
    assert body(post)["kind"] == "PURCHASE"
    assert "kind_label" not in body(post)


def test_an_exact_label_is_kept_without_asking(backend) -> None:
    backend.labels = {"kind_labels": ["Flat share"], "unit_labels": []}
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "OTHER")
    say(at, "flat SHARE")  # equal ignoring case: nothing to ask
    assert not has_text(at, "Did you mean")
    assert has_text(at, Q4)


# --- R5: POST /items/check after the target and after the floor ---


def to_target(at) -> None:
    to_kind(at)
    pick(at, "setup_kind_1", "PURCHASE")
    say(at, "Monthly rent")
    pick(at, "setup_unit_1", "CURRENCY")
    pick(at, "setup_direction_1", "LESS")
    say(at, "5200")


def test_target_is_checked_and_a_422_asks_again(backend) -> None:
    sentence = (
        "Your target should be below what you have now (5,200), since you want less."
    )
    backend.check_item.respond(
        422,
        json={
            "detail": [{"loc": ["body"], "msg": sentence, "type": "target_not_better"}]
        },
    )
    at = run_app(new=1)
    to_target(at)
    say(at, "5300")
    assert not at.exception
    assert body(backend.check_item) == {
        "name": "Monthly rent",
        "unit": "CURRENCY",
        "direction": "LESS",
        "start_value": 5200.0,
        "target_value": 5300.0,
        "walk_away_value": 5200.0,  # the floor comes next
    }
    assert has_text(at, sentence)
    assert count_text(at, Q8) == 2  # asked again
    assert not has_text(at, Q9)
    backend.check_item.respond(200, json={"ok": True})
    say(at, "4800")
    assert has_text(at, Q9)


def test_floor_is_checked_and_a_422_asks_again(backend, mock) -> None:
    sentence = (
        "Your floor should be between what you have now (5,200) "
        "and your target (4,800)."
    )
    at = run_app(new=1)
    to_target(at)
    say(at, "4800")
    backend.check_item.respond(
        422,
        json={
            "detail": [{"loc": ["body"], "msg": sentence, "type": "floor_out_of_range"}]
        },
    )
    say(at, "6000")
    assert body(backend.check_item)["walk_away_value"] == 6000.0
    assert has_text(at, sentence)
    assert count_text(at, Q9) == 2
    assert not has_text(at, Q10)


# --- R5: avatars and the profile ---


def avatars(at, role: str) -> list[str]:
    return [m.avatar for m in at.chat_message if m.name == role]


def svg_text(avatar: str) -> str:
    assert avatar.startswith("data:image/svg+xml;base64,"), avatar[:40]
    return base64.b64decode(avatar.split(",", 1)[1]).decode()


AVATAR_1 = "/app/static/avatars/avatar-man.webp"
AVATAR_2 = "/app/static/avatars/avatar-woman.webp"


def test_setup_avatars_are_the_coach_and_the_profile_choice(backend) -> None:
    backend.profile = {**backend.profile, "avatar": "preset-2"}
    at = run_app(new=1)
    say(at, "Rent renewal")
    assert set(avatars(at, "assistant")) == {"/app/static/avatars/coach.png"}
    assert avatars(at, "user") == [AVATAR_2]


def test_practice_avatars_are_yours_and_their_initials(chat) -> None:
    chat.profile = {**chat.profile, "avatar": "preset-1"}
    at = run_app(attempt=12)
    assert not at.exception
    assert avatars(at, "user") == [AVATAR_1] * 2
    them = avatars(at, "assistant")
    assert len(them) == 2
    drawn = svg_text(them[0])
    assert ">M</text>" in drawn  # "my manager": the article is left out
    assert "#F6E3D6" in drawn  # peach


def test_a_legacy_uploaded_avatar_falls_back_without_fetching_it(backend) -> None:
    backend.profile = {**backend.profile, "avatar": "image:3"}
    backend.images = {3: REAL_PNG}
    at = run_app(new=1)
    say(at, "Rent renewal")
    assert avatars(at, "user") == [AVATAR_1]
    assert backend.get_image.call_count == 0
    assert backend.list_images.call_count == 0


@pytest.mark.parametrize("image", [None, PNG])  # gone (404), or unreadable
def test_unavailable_legacy_images_use_the_built_in_default(
    backend, mock, image
) -> None:
    backend.profile = {**backend.profile, "display_name": "Roni", "avatar": "image:3"}
    backend.images = {} if image is None else {3: image}
    patch = mock.patch("/profile").respond(200, json=backend.profile)
    at = run_app(new=1)
    say(at, "Rent renewal")
    assert avatars(at, "user") == [AVATAR_1]
    assert at.button(key="profile_pick_preset-1").proto.type == "primary"
    assert patch.call_count == 0


def tiles(at) -> list:
    return [b for b in at.button if (b.key or "").startswith("profile_pick_")]


def test_the_picker_offers_two_neutrally_named_avatars(backend) -> None:
    backend.images = {3: REAL_PNG, 7: REAL_PNG}
    at = run_app()
    assert [(b.key, b.label) for b in tiles(at)] == [
        ("profile_pick_preset-1", f"![Avatar 1 (selected)]({AVATAR_1})"),
        ("profile_pick_preset-2", f"![Avatar 2]({AVATAR_2})"),
    ]
    assert [b.key for b in tiles(at) if b.proto.type == "primary"] == [
        "profile_pick_preset-1"
    ]
    assert not has_text(at, "Selected avatar:")
    assert not [b for b in at.button if (b.key or "").startswith("profile_remove_")]
    assert not [b for b in at.button if shown(b.label) == "Save"]
    assert not at.get("file_uploader")


def test_clicking_a_tile_saves_it_at_once(backend, mock) -> None:
    def save_avatar(request: httpx.Request) -> httpx.Response:
        backend.profile.update(json.loads(request.content))
        return httpx.Response(200, json=backend.profile)

    patch = mock.patch("/profile").mock(side_effect=save_avatar)
    at = run_app()
    at.button(key="profile_pick_preset-1").click().run()  # already selected
    assert patch.call_count == 0
    at.button(key="profile_pick_preset-2").click().run()
    assert not at.exception
    assert body(patch) == {"avatar": "preset-2"}
    assert at.button(key="profile_pick_preset-2").proto.type == "primary"
    assert (
        at.button(key="profile_pick_preset-2").label
        == f"![Avatar 2 (selected)]({AVATAR_2})"
    )


def test_selecting_the_default_replaces_a_legacy_upload_choice(backend, mock) -> None:
    backend.profile = {**backend.profile, "avatar": "image:3"}
    backend.images = {3: REAL_PNG}
    patch = mock.patch("/profile").respond(
        200, json={**backend.profile, "avatar": "preset-1"}
    )
    at = run_app()
    at.button(key="profile_pick_preset-1").click().run()
    assert body(patch) == {"avatar": "preset-1"}
    assert backend.delete_image.call_count == 0
    assert backend.images == {3: REAL_PNG}


def test_the_display_name_saves_on_enter_and_only_when_changed(backend, mock) -> None:
    patch = mock.patch("/profile").respond(
        200, json={**backend.profile, "display_name": "Roni"}
    )
    at = run_app()
    at.text_input(key="profile_name").set_value("You ").run()  # the same, stripped
    assert patch.call_count == 0
    at.text_input(key="profile_name").set_value("Roni").run()
    assert not at.exception
    assert body(patch) == {"display_name": "Roni"}
    assert has_text(at, "Profile saved.")


def test_an_empty_display_name_is_said_in_words(backend, mock) -> None:
    detail = [
        {
            "loc": ["body", "display_name"],
            "msg": "String should have at least 1 character",
            "type": "string_too_short",
        }
    ]
    mock.patch("/profile").respond(422, json={"detail": detail})
    at = run_app()
    at.text_input(key="profile_name").set_value("").run()
    assert not at.exception
    assert has_text(at, "Display name: String should have at least 1 character.")


def test_selecting_an_avatar_keeps_old_uploaded_files(backend, mock) -> None:
    backend.images = {3: REAL_PNG}
    image_upload = mock.post("/profile/images").respond(500)
    patch = mock.patch("/profile").respond(
        200, json={**backend.profile, "avatar": "preset-2"}
    )
    at = run_app()
    at.button(key="profile_pick_preset-2").click().run()
    assert not at.exception
    assert body(patch) == {"avatar": "preset-2"}
    assert backend.delete_image.call_count == 0
    assert image_upload.call_count == 0
    assert backend.images == {3: REAL_PNG}


def test_avatar_selection_is_not_sent_again_on_rerun(backend, mock) -> None:
    patch = mock.patch("/profile").respond(
        200, json={**backend.profile, "avatar": "preset-2"}
    )
    at = run_app()
    at.button(key="profile_pick_preset-2").click().run()
    assert not at.exception
    assert body(patch) == {"avatar": "preset-2"}
    at.run()
    assert patch.call_count == 1


@pytest.mark.parametrize(
    ("status", "detail", "sentence"),
    [
        (
            422,
            [
                {
                    "loc": ["body", "avatar"],
                    "msg": "Choose a valid avatar.",
                    "type": "value_error",
                }
            ],
            "Choose a valid avatar.",
        ),
        (409, "This avatar could not be saved.", "This avatar could not be saved."),
    ],
)
def test_a_refused_avatar_selection_keeps_the_previous_choice(
    backend, mock, status, detail, sentence
) -> None:
    patch = mock.patch("/profile").respond(status, json={"detail": detail})
    at = run_app()
    at.button(key="profile_pick_preset-2").click().run()
    assert not at.exception
    assert patch.call_count == 1
    assert body(patch) == {"avatar": "preset-2"}
    assert has_text(at, sentence)
    assert at.button(key="profile_pick_preset-1").proto.type == "primary"
    assert at.button(key="profile_pick_preset-2").proto.type == "tertiary"


# --- R6: examples ---

EXAMPLE = {
    **SCENARIO,
    "id": 1,
    "title": "Annual salary review",
    "is_example": True,
    "meeting_at": "2099-12-03T09:00:00Z",  # sooner than any user meeting below
}


def example_pills(at) -> int:
    """Example pills in the main area (the sidebar has its own since R7).
    st.badge renders as Markdown: ":gray-badge[:material/school: Example]"."""
    main = [shown(m.value) for m in at.main.markdown]
    return sum(1 for t in main if "-badge[" in t and "Example]" in t)


def test_example_cards_say_example(backend) -> None:
    backend.scenarios = [EXAMPLE, SCENARIO]
    at = run_app()
    assert not at.exception
    assert example_pills(at) == 1  # the example's card only, not the user's


def test_the_room_header_says_example(backend) -> None:
    backend.scenarios = [EXAMPLE, SCENARIO]
    assert example_pills(run_app(scenario=1)) == 1
    assert example_pills(run_app(scenario=4)) == 0


def next_up_title(at, titles: list[str]) -> str:
    """The first scenario title shown after "Next up" (the sidebar comes first)."""
    heading = "Next up" if has_text(at, "Next up") else "Try an example"
    after = texts(at)[index_of(at, heading) :]
    return next(t for t in after if t in titles)


def test_next_up_never_picks_an_example_when_a_user_scenario_exists(backend):
    # The example has the nearest meeting and the user's scenario has none:
    # the user's scenario is still next up.
    backend.scenarios = [EXAMPLE, SCENARIO]
    at = run_app()
    assert next_up_title(at, ["Annual salary review", "Salary review"]) == (
        "Salary review"
    )
    assert has_text(at, "Open a negotiation below to practise, or start a new one.")


def test_next_up_uses_an_example_when_there_is_nothing_else(backend) -> None:
    backend.scenarios = [EXAMPLE, {**EXAMPLE, "id": 2, "title": "Buying a car"}]
    at = run_app()
    assert not at.exception
    titles = ["Annual salary review", "Buying a car"]
    assert next_up_title(at, titles) == "Annual salary review"  # nearest meeting


# --- R6: Undo in the set-up chat ---


def undo(at) -> None:
    at.button(key="setup_undo").click().run()
    assert not at.exception


def test_no_undo_before_the_first_answer(backend) -> None:
    at = run_app(new=1)
    assert not [b for b in at.button if b.key == "setup_undo"]


def test_undo_reopens_a_choice_with_its_pills(backend, mock) -> None:
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    say(at, "Rent renewal")
    say(at, "the landlord")
    pick(at, "setup_kind_1", "PURCHASE")
    assert has_text(at, Q4)
    undo(at)
    assert not has_text(at, Q4)
    assert not has_text(at, "Purchase")  # the answer is gone
    assert count_text(at, Q3) == 1  # asked once, not twice
    kinds = at.button_group(key="setup_kind_1")
    assert kinds.value is None  # the input is back, with nothing chosen
    assert at.chat_input(key="setup_input").disabled  # a choice, not typing
    assert has_text(at, "the landlord")  # earlier answers stay
    pick(at, "setup_kind_1", "FREELANCE")
    say(at, "Monthly rent")
    pick(at, "setup_unit_1", "CURRENCY")
    pick(at, "setup_direction_1", "LESS")
    for value in ("5200", "4800", "5000"):
        say(at, value)
    pick(at, "setup_more_1", "DONE")
    pick(at, "setup_no_date", "No date yet")
    at.button(key="setup_create").click().run()
    assert body(post)["kind"] == "FREELANCE"


def test_undo_reopens_a_typed_answer_and_goes_back_only_one(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    say(at, "the landlord")
    undo(at)
    assert has_text(at, "Rent renewal")  # one step back only
    assert not has_text(at, "the landlord")
    assert count_text(at, Q2) == 1
    assert not has_text(at, Q3)
    assert not at.chat_input(key="setup_input").disabled  # typing again
    say(at, "the agency")
    assert has_text(at, "the agency") and has_text(at, Q3)


def test_undo_after_a_rejected_number_removes_it(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    say(at, "the landlord")
    pick(at, "setup_kind_1", "PURCHASE")
    say(at, "Monthly rent")
    pick(at, "setup_unit_1", "CURRENCY")
    pick(at, "setup_direction_1", "LESS")
    say(at, "lots")
    assert has_text(at, "isn't a number")
    undo(at)
    assert not has_text(at, "isn't a number")
    assert count_text(at, Q7) == 1
    assert has_text(at, "Lower is better")  # the answer before it stays


def test_undo_reopens_a_did_you_mean(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    say(at, "the landlord")
    pick(at, "setup_kind_1", "OTHER")
    say(at, "Purchse")
    at.button_group(key="setup_confirm_kind_label_1").set_value(
        "No, keep Purchse"
    ).run()
    assert has_text(at, Q4)
    undo(at)  # back to the question "Did you mean Purchase?"
    assert not has_text(at, Q4)
    confirm = at.button_group(key="setup_confirm_kind_label_1")
    assert confirm.value is None
    undo(at)  # and once more: the label question, typing again
    assert not has_text(at, "Did you mean")
    assert not at.chat_input(key="setup_input").disabled


# --- R7: wording, long names, "Other: <label>" and saved labels ---


def realistic_check(request: httpx.Request) -> httpx.Response:
    """POST /items/check with the backend's two whole-item rules and sentences."""
    item = json.loads(request.content)
    start, target = item["start_value"], item["target_value"]
    floor = item["walk_away_value"]
    more = item["direction"] == "MORE"
    if (target <= start) if more else (target >= start):
        way = "above" if more else "below"
        msg = f"Your target should be {way} what you have now ({start:,.0f})."
        return httpx.Response(
            422,
            json={
                "detail": [{"loc": ["body"], "msg": msg, "type": "target_not_better"}]
            },
        )
    low, high = sorted((start, target))
    if not low <= floor <= high:
        msg = "Your floor should be between what you have now and your target."
        return httpx.Response(
            422,
            json={
                "detail": [{"loc": ["body"], "msg": msg, "type": "floor_out_of_range"}]
            },
        )
    return httpx.Response(200, json={"ok": True})


def test_the_new_unit_and_direction_words(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    say(at, "the landlord")
    pick(at, "setup_kind_1", "PURCHASE")
    say(at, "Monthly rent")
    assert has_text(at, "What kind of number is it?")
    units = [shown(o) for o in at.button_group(key="setup_unit_1").options]
    assert units == [
        "Money (a price, a salary)", "Days", "Hours", "Percent", "A count", "Other…",
    ]  # fmt: skip
    pick(at, "setup_unit_1", "CURRENCY")
    assert has_text(at, "Is a higher number better for you?")
    ways = [shown(o) for o in at.button_group(key="setup_direction_1").options]
    assert ways == [
        "Higher is better (like a salary)",
        "Lower is better (like a price you pay)",
    ]
    pick(at, "setup_direction_1", "MORE")
    assert has_text(at, "Higher is better (like a salary)")  # the answer shown


LONG = "Salary and title review before the annual budget cycle closes"


def test_a_long_name_asks_keep_or_shorten(backend) -> None:
    at = run_app(new=1)
    say(at, LONG)
    assert has_text(at, "That's a bit long for a name. Keep it, or shorten it?")
    assert not has_text(at, Q2)
    confirm = at.button_group(key="setup_confirm_title_1")
    assert [shown(o) for o in confirm.options] == ["Keep it", "Shorten it"]
    confirm.set_value("Shorten it").run()
    assert count_text(at, Q1) == 2  # asked again
    say(at, "Budget review")
    assert has_text(at, Q2)


def test_keeping_a_long_name_uses_it(backend, mock) -> None:
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    say(at, LONG)
    at.button_group(key="setup_confirm_title_1").set_value("Keep it").run()
    assert has_text(at, Q2)
    say(at, "my manager")
    pick(at, "setup_kind_1", "JOB_TERMS")
    say(at, "Salary")
    rest_of_item(at)
    at.button(key="setup_create").click().run()
    assert body(post)["title"] == LONG


def your_messages(at) -> list[str]:
    yours = [m for m in at.chat_message if m.name == "user"]
    return [shown(m.markdown[0].value) for m in yours]


def test_other_says_other_then_the_label_and_saves_it(backend) -> None:
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "OTHER")
    assert your_messages(at)[-1] == "Other"  # "Other", not "Other…"
    assert not has_text(at, "Other…")
    assert index_of(at, "Other") < index_of(at, "What would you call it?")
    # "Other" has no pencil: there is nothing to change in it.
    assert not [b for b in at.button if b.key == "setup_change_kind_1"]
    say(at, "Flat share")
    assert your_messages(at)[-2:] == ["Other", "Flat share"]
    assert count_text(at, "Flat share") == 1
    assert body(backend.save_label) == {"kind": "kind", "text": "Flat share"}
    # The pencil for the kind sits on the label's message.
    assert at.button(key="setup_change_kind_1")


def test_undo_after_the_label_reopens_the_label_then_the_kind(backend) -> None:
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "OTHER")
    say(at, "Flat share")
    assert has_text(at, Q4)
    undo(at)  # back to "What would you call it?", typing again
    assert your_messages(at)[-1] == "Other"
    assert count_text(at, "What would you call it?") == 1
    assert not has_text(at, Q4)
    assert not at.chat_input(key="setup_input").disabled
    undo(at)  # once more: the kind pills, nothing chosen
    assert "Other" not in your_messages(at)
    assert not has_text(at, "What would you call it?")
    assert at.button_group(key="setup_kind_1").value is None
    assert at.chat_input(key="setup_input").disabled


def test_a_confirmed_near_miss_is_saved_as_typed(backend) -> None:
    backend.labels = {"kind_labels": ["Flat share"], "unit_labels": []}
    at = run_app(new=1)
    near_miss(at)
    assert your_messages(at)[-2:] == ["Other", "Flat shre"]
    assert backend.save_label.call_count == 0  # nothing saved before the answer
    at.button_group(key="setup_confirm_kind_label_1").set_value(
        "No, keep Flat shre"
    ).run()
    assert body(backend.save_label) == {"kind": "kind", "text": "Flat shre"}


def test_a_unit_label_is_saved_as_a_unit(backend) -> None:
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "PURCHASE")
    say(at, "Coaching")
    pick(at, "setup_unit_1", "CUSTOM")
    say(at, "sessions")
    assert your_messages(at)[-2:] == ["Other", "sessions"]
    assert body(backend.save_label) == {"kind": "unit", "text": "sessions"}


def test_saved_labels_are_offered_after_a_reload(backend) -> None:
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "OTHER")
    say(at, "Flat share")
    # Leave without creating anything, then start again in a new session. The
    # set-up was kept as a draft; starting over still offers the label.
    again = run_app(new=1)
    pick(again, "setup_resume", "Start over")
    again.button(key="setup_discard_yes").click().run()
    to_kind(again)
    kinds = [shown(o) for o in again.button_group(key="setup_kind_1").options]
    assert "Flat share" in kinds
    assert backend.list_scenarios.call_count >= 1
    assert not [c for c in backend.mock.calls if c.request.method == "POST"
                and c.request.url.path == "/scenarios"]  # fmt: skip


def test_a_label_the_backend_refuses_is_asked_again(backend) -> None:
    detail = [
        {
            "loc": ["body", "text"],
            "msg": "A unit name can be at most 20 characters; shorten it.",
            "type": "unit_label_too_long",
        }
    ]
    backend.save_label.mock(side_effect=None).respond(422, json={"detail": detail})
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "PURCHASE")
    say(at, "Coaching")
    pick(at, "setup_unit_1", "CUSTOM")
    say(at, "sessions of one hour each")
    assert has_text(at, "A unit name can be at most 20 characters; shorten it.")
    assert count_text(at, "What do you measure it in?") == 2
    assert not has_text(at, Q6)


# --- R7: the pencil changes one answer; only answers that break are asked ---


def through_floor(at) -> None:
    """Rent renewal: LESS, now 5,200, target 4,800, floor 5,000; at Q10."""
    to_target(at)
    say(at, "4800")
    say(at, "5000")
    assert has_text(at, Q10)


def pencil(at, key: str):
    button = at.button(key=key)
    assert shown(button.label) == "Change this answer"
    button.click().run()
    assert not at.exception


def test_every_kept_answer_has_a_pencil(backend) -> None:
    at = run_app(new=1)
    through_floor(at)
    keys = {b.key for b in at.button if (b.key or "").startswith("setup_change_")}
    assert keys == {
        "setup_change_title_1",
        "setup_change_counterpart_1",
        "setup_change_kind_1",
        "setup_change_item_name_1",
        "setup_change_unit_1",
        "setup_change_direction_1",
        "setup_change_start_1",
        "setup_change_target_1",
        "setup_change_floor_1",
    }


def test_the_pencil_prefills_and_changes_a_text_answer(backend) -> None:
    at = run_app(new=1)
    through_floor(at)
    pencil(at, "setup_change_counterpart_1")
    box = at.text_input(key="setup_edit_text")
    assert box.value == "the landlord"  # prefilled
    box.set_value("the agency")
    at.button(key="setup_edit_save").click().run()
    assert has_text(at, "the agency")
    assert not has_text(at, "the landlord")
    assert count_text(at, Q10) == 1  # nothing asked again
    assert not [b for b in at.button if b.key == "setup_edit_save"]


def test_the_pencil_prefills_a_choice(backend) -> None:
    at = run_app(new=1)
    through_floor(at)
    pencil(at, "setup_change_kind_1")
    choice = at.button_group(key="setup_edit_choice")
    assert choice.value == "PURCHASE"
    choice.set_value("FREELANCE")
    at.button(key="setup_edit_save").click().run()
    assert has_text(at, "Freelance")


def test_a_change_that_breaks_a_later_answer_asks_only_that_one(backend) -> None:
    backend.check_item.mock(side_effect=realistic_check)
    at = run_app(new=1)
    through_floor(at)
    pencil(at, "setup_change_start_1")
    assert at.text_input(key="setup_edit_text").value == "5,200"
    at.text_input(key="setup_edit_text").set_value("4,900")
    at.button(key="setup_edit_save").click().run()
    # The start is saved; the floor (5,000) is no longer between 4,900 and
    # 4,800, so only the floor is asked again, with the backend's reason.
    assert has_text(at, "4,900")
    assert has_text(at, "Your floor should be between what you have now")
    assert count_text(at, Q9) == 2
    assert count_text(at, Q8) == 1  # the target still holds: not asked
    sent = json.loads(backend.check_item.calls.last.request.content)
    assert (sent["start_value"], sent["walk_away_value"]) == (4900.0, 5000.0)
    say(at, "4850")
    assert count_text(at, Q10) == 2  # back where the user was
    assert not has_text(at, Q11)


def test_a_change_that_breaks_itself_is_not_saved(backend) -> None:
    backend.check_item.mock(side_effect=realistic_check)
    at = run_app(new=1)
    through_floor(at)
    pencil(at, "setup_change_target_1")
    at.text_input(key="setup_edit_text").set_value("5,500")  # worse than now
    at.button(key="setup_edit_save").click().run()
    assert has_text(at, "Your target should be below what you have now (5,200).")
    assert at.text_input(key="setup_edit_text")  # the editor stays open
    assert not has_text(at, "5,500") or at.text_input(key="setup_edit_text")
    at.button(key="setup_edit_cancel").click().run()
    assert has_text(at, "4,800")
    assert count_text(at, Q8) == 1


def test_a_pencil_change_can_be_undone(backend) -> None:
    at = run_app(new=1)
    through_floor(at)
    pencil(at, "setup_change_counterpart_1")
    at.text_input(key="setup_edit_text").set_value("the agency")
    at.button(key="setup_edit_save").click().run()
    undo(at)
    assert has_text(at, "the landlord")
    assert not has_text(at, "the agency")


# --- R7: the draft card, edited in place ---


def to_draft(at) -> None:
    through_floor(at)
    pick(at, "setup_more_1", "DONE")
    pick(at, "setup_no_date", "No date yet")
    assert at.button(key="setup_create")


def test_the_draft_card_has_no_difficulty_and_no_change_something(backend) -> None:
    at = run_app(new=1)
    to_draft(at)
    keys = {w.key for w in [*at.button, *at.button_group]}
    assert "setup_difficulty" not in keys and "setup_change" not in keys
    assert not has_text(at, "Difficulty")
    assert at.text_input(key="draft_title").value == "Flat lease"
    assert at.text_input(key="draft_counterpart").value == "the landlord"
    assert at.button_group(key="draft_kind").value == "PURCHASE"
    [table] = at.data_editor
    assert list(table.value.columns) == [
        "Item", "Unit", "Now", "Your floor", "Your target",
    ]  # fmt: skip


def test_draft_card_edits_go_into_the_create_body(backend, mock) -> None:
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    at = run_app(new=1)
    to_draft(at)
    at.text_input(key="draft_title").set_value("Rent renewal 2027").run()
    assert has_text(at, "Rent renewal 2027")  # the chat shows the new name
    at.session_state["draft_items"] = {
        "edited_rows": {0: {"Your target": 4700}},
        "added_rows": [],
        "deleted_rows": [],
    }
    at.run()
    assert not at.exception
    sent = json.loads(backend.check_item.calls.last.request.content)
    assert sent["target_value"] == 4700.0
    at.button(key="setup_create").click().run()
    assert body(post)["title"] == "Rent renewal 2027"
    assert body(post)["items"][0]["target_value"] == 4700.0
    assert "difficulty" not in body(post)


def test_a_draft_table_edit_the_backend_refuses_is_said_under_it(backend) -> None:
    backend.check_item.mock(side_effect=realistic_check)
    at = run_app(new=1)
    to_draft(at)
    calls = backend.check_item.call_count
    at.session_state["draft_items"] = {
        "edited_rows": {0: {"Your floor": 6000}},
        "added_rows": [],
        "deleted_rows": [],
    }
    at.run()
    assert backend.check_item.call_count == calls + 1  # once per change
    assert has_text(
        at,
        "Item 1: Your floor should be between what you have now and your target.",
    )
    at.run()
    assert backend.check_item.call_count == calls + 1  # not again on a rerun


# --- R7: the room's toughness and the practice note ---


def test_practice_level_pills_before_the_first_try(backend, mock) -> None:
    patch = mock.patch("/scenarios/4").respond(
        200, json={**SCENARIO, "difficulty": "HARD"}
    )
    at = run_app(scenario=4)
    assert has_text(at, "Practice level")
    assert not has_text(at, "How tough")
    pills = at.button_group(key="level_4")
    assert [shown(o) for o in pills.options] == ["Easy", "Medium", "Hard"]
    assert pills.value == "MEDIUM"
    for line in (
        "Easy: Offers improve quickly, and your target can be within reach.",
        "Medium: Offers move in smaller steps and usually stop short of your target.",
        "Hard: Offers improve more slowly and usually stop farther from your target.",
    ):
        assert has_text(at, line)
    pills.set_value("HARD").run()
    assert not at.exception
    assert body(patch) == {"difficulty": "HARD"}
    assert has_text(at, "Saved “Salary review”.")


def test_practice_level_is_locked_after_a_try(backend) -> None:
    backend.summaries[4] = summary(tries=1)
    at = run_app(scenario=4)
    assert not [g for g in at.button_group if g.key == "level_4"]
    assert has_text(
        at,
        "Medium: Offers move in smaller steps and usually stop short of your target.",
    )
    assert has_text(at, "Locked so your tries stay comparable.")
    assert at.button(key="other_level_4").label == "Practise at another level"


def test_practise_at_another_level_copies_and_opens_the_copy(backend, mock) -> None:
    backend.summaries[4] = summary(tries=1)
    copy = {**SCENARIO, "id": 8, "title": "Salary review (Hard)", "difficulty": "HARD"}
    route = mock.post("/scenarios/4/copy").mock(
        side_effect=lambda request: (
            backend.scenarios.insert(0, copy) or httpx.Response(201, json=copy)
        )
    )
    at = run_app(scenario=4)
    at.button(key="other_level_4").click().run()
    levels = at.button_group(key="copy_level_4")
    assert [shown(o) for o in levels.options] == ["Easy", "Hard"]  # the others
    assert has_text(
        at,
        "Hard: Offers improve more slowly and usually stop farther from your target.",
    )
    assert has_text(at, "A copy with the same numbers and arguments, and no tries yet.")
    at.button(key="copy_submit_4").click().run()
    assert has_text(at, "Pick a level first.")
    assert route.call_count == 0
    at.button_group(key="copy_level_4").set_value("HARD").run()
    at.button(key="copy_submit_4").click().run()
    assert not at.exception
    assert body(route) == {"difficulty": "HARD"}
    assert has_text(at, "Created “Salary review (Hard)”.")
    assert at.query_params["scenario"] == "8"  # the copy's room


NOTE = (
    "Sent messages stay in this chat. To redo a round, choose "
    "Try a different answer here below your message."
)


def test_practice_intro_appears_on_entry_and_returns_after_leaving(backend) -> None:
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12, enter_practice=False)
    assert has_text(at, NOTE)
    assert not at.chat_input
    at.button(key="enter_practice_12").click().run()
    assert has_text(at, "Send your first message below to start the negotiation.")
    assert not has_text(at, NOTE)
    assert at.chat_input(key="reply_12")
    at.button(key="back_12").click().run()
    assert not [b for b in at.button if b.key == "add_argument_4"]
    at.button(key="try_chip_12").click().run()
    assert has_text(at, NOTE)
    assert not at.chat_input


# --- R7: the sidebar entries and the profile row ---


def popover_labels(at) -> list[str]:
    found = []

    def walk(node) -> None:
        if getattr(node, "type", None) == "popover":
            found.append(node.proto.popover.label)
        for child in getattr(node, "children", {}).values():
            walk(child)

    walk(at._tree)
    return found


def test_the_profile_row_shows_the_avatar_and_name(backend) -> None:
    backend.profile = {**backend.profile, "display_name": "Roni", "avatar": "preset-2"}
    at = run_app()
    assert f"![]({AVATAR_2}) Roni" in popover_labels(at)
    assert not has_text(at, "Your profile")


def test_sidebar_entries_group_title_and_line_and_mark_examples(backend) -> None:
    backend.scenarios = [EXAMPLE, SCENARIO]
    at = run_app()
    lines = [shown(c.value) for c in at.sidebar.caption]
    assert "no date · 0 of 4 ready" in lines  # the user's own: no pill
    assert any(line.endswith(":gray-badge[Example]") for line in lines)
    assert sum(":gray-badge[Example]" in line for line in lines) == 1


# --- R8: the set-up's draft on the backend ---


def test_every_answer_is_kept_as_the_draft(backend) -> None:
    at = run_app(new=1)
    assert backend.put_draft.call_count == 0  # nothing to keep before an answer
    say(at, "Rent renewal")
    assert backend.draft["answers"]["title"] == "Rent renewal"
    assert backend.draft["step"] == "counterpart"
    say(at, "the landlord")
    assert backend.draft["answers"]["counterpart"] == "the landlord"
    assert len(backend.draft["history"]) == 2  # Undo survives a reload
    assert set(body(backend.put_draft)) == {"state"}
    assert "editing" not in backend.draft and "draft_errors" not in backend.draft


def test_the_sidebar_shows_the_draft(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent *renewal*")
    entry = at.button(key="nav_draft")
    assert shown(entry.label) == "Draft: Rent *renewal*"
    backend.draft = {"answers": {"items": [{}]}, "log": [], "step": "title"}
    assert shown(run_app().button(key="nav_draft").label) == "Draft: New negotiation"
    backend.draft = None
    assert not [b for b in run_app().button if b.key == "nav_draft"]


def test_a_draft_that_is_not_a_set_up_is_ignored(backend) -> None:
    backend.draft = {"something": "else"}
    at = run_app(new=1)
    assert not at.exception
    assert not [b for b in at.button if b.key == "nav_draft"]
    assert has_text(at, Q1)


def make_draft(backend) -> None:
    """A draft from an earlier visit: two answers, waiting at Q3."""
    at = run_app(new=1)
    say(at, "Rent renewal")
    say(at, "the landlord")
    assert backend.draft is not None


def test_opening_new_with_a_draft_asks_continue_or_start_over(backend) -> None:
    make_draft(backend)
    at = run_app(new=1)  # a new session, as after a reload
    assert has_text(at, "Continue your draft or start over?")
    resume = at.button_group(key="setup_resume")
    assert [shown(o) for o in resume.options] == ["Continue", "Start over"]
    assert at.chat_input(key="setup_input").disabled
    assert not has_text(at, Q1)
    pick(at, "setup_resume", "Continue")
    assert has_text(at, "the landlord") and has_text(at, Q3)
    assert count_text(at, Q3) == 1
    undo(at)  # the Undo history came back with it
    assert not has_text(at, "the landlord")


def test_start_over_deletes_the_draft(backend) -> None:
    make_draft(backend)
    at = run_app(new=1)
    pick(at, "setup_resume", "Start over")
    assert backend.delete_draft.call_count == 0
    at.button(key="setup_discard_no").click().run()
    assert backend.delete_draft.call_count == 0
    assert backend.draft is not None
    pick(at, "setup_resume", "Start over")
    at.button(key="setup_discard_yes").click().run()
    assert backend.delete_draft.call_count == 1
    assert backend.draft is None
    assert has_text(at, "Your draft was deleted.")
    assert has_text(at, Q1) and not has_text(at, "the landlord")


def test_the_sidebar_draft_continues_without_asking(backend) -> None:
    make_draft(backend)
    at = run_app()
    at.button(key="nav_draft").click().run()
    assert not at.exception
    assert not has_text(at, "Continue your draft or start over?")
    assert has_text(at, "the landlord") and has_text(at, Q3)


def test_new_negotiation_in_the_same_session_asks_too(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    at.button(key="nav_new").click().run()
    assert has_text(at, "Continue your draft or start over?")


def test_undo_back_to_no_answers_deletes_the_draft(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    assert backend.draft is not None
    undo(at)
    assert backend.draft is None
    assert not [b for b in at.button if b.key == "nav_draft"]


def test_a_set_up_too_long_for_a_draft_says_so(backend) -> None:
    at = run_app(new=1)
    say(at, "x" * 21_000)  # one answer larger than 20 KB on its own
    assert backend.put_draft.call_count == 0
    assert has_text(
        at,
        "This set-up is too long to keep as a draft. It stays here until you "
        "leave the page.",
    )


def test_discard_asks_first_then_deletes_the_draft(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    at.button(key="setup_discard").click().run()
    assert has_text(at, "Your answers will be lost.")
    at.button(key="setup_discard_no").click().run()  # Keep going
    assert backend.draft is not None
    assert not has_text(at, "Your answers will be lost.")
    at.button(key="setup_discard").click().run()
    at.button(key="setup_discard_yes").click().run()
    assert not at.exception
    assert backend.draft is None
    assert has_text(at, "Set-up discarded.")
    assert "new" not in at.query_params  # back on the Overview


def test_create_starts_a_try_and_opens_the_chat_with_the_tip(backend, mock) -> None:
    created = {**SCENARIO, "id": 5, "title": "Rent renewal"}
    backend.scenarios.insert(0, created)
    post = mock.post("/scenarios").respond(201, json=created)
    at = run_app(new=1)
    set_up_rent(at)
    assert backend.draft is not None
    at.button(key="setup_create").click().run()
    assert not at.exception
    assert post.call_count == 1
    assert backend.draft is None  # creating deletes the draft
    assert backend.create_attempt.calls.last.request.url.path == "/scenarios/5/attempts"
    new_id = backend.attempts[-1]["id"]
    assert at.query_params["attempt"] == str(new_id)
    assert has_text(
        at,
        "Created “Rent renewal”. New try started. Your first message opens the "
        "conversation.",
    )
    at.button(key=f"enter_practice_{new_id}").click().run()
    tip = "Tip: use Manage saved arguments to turn your own points into quick replies."
    assert has_text(at, tip)
    assert index_of(at, tip) < index_of(at, "Waiting for their first offer")
    # A try started from the room has no tip.
    assert not has_text(run_app(attempt=new_id), tip)


def test_when_the_try_cant_start_the_room_opens_and_says_why(backend, mock) -> None:
    created = {**SCENARIO, "id": 5, "title": "Rent renewal"}
    backend.scenarios.insert(0, created)
    mock.post("/scenarios").respond(201, json=created)
    backend.create_attempt.mock(side_effect=None).respond(500)
    at = run_app(new=1)
    set_up_rent(at)
    at.button(key="setup_create").click().run()
    assert not at.exception
    assert at.query_params["scenario"] == "5"
    assert has_text(at, "Created “Rent renewal”.")
    assert has_text(
        at, "Something went wrong (HTTP 500). Reload the page and try again."
    )


# --- R8: suggestions under the item question ---


@pytest.mark.parametrize(
    ("kind", "names"),
    [
        ("JOB_TERMS", ["Salary", "Days off", "Remote days", "Bonus"]),
        ("PURCHASE", ["Price", "Warranty months", "Delivery days"]),
        ("FREELANCE", ["Hourly rate", "Project price", "Deadline days"]),
    ],
)
def test_the_item_question_suggests_names_by_kind(backend, kind, names) -> None:
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", kind)
    assert has_text(at, Q4)
    assert [shown(o) for o in at.button_group(key="setup_item_name_1").options] == names
    assert not at.chat_input(key="setup_input").disabled  # typing still works
    pick(at, "setup_item_name_1", names[0])
    assert your_messages(at)[-1] == names[0]
    assert has_text(at, Q5)


def test_other_kinds_get_no_suggestions_and_used_names_are_left_out(backend):
    at = run_app(new=1)
    to_kind(at)
    pick(at, "setup_kind_1", "OTHER")
    say(at, "Flat share")
    assert not [g for g in at.button_group if g.key == "setup_item_name_1"]
    # A purchase whose first item is "Price": the second offers the rest.
    at = run_app(new=1)
    pick(at, "setup_resume", "Start over")
    at.button(key="setup_discard_yes").click().run()
    to_kind(at)
    pick(at, "setup_kind_1", "PURCHASE")
    pick(at, "setup_item_name_1", "Price")
    pick(at, "setup_unit_1", "CURRENCY")
    finish_item_before_more(at)
    pick(at, "setup_more_1", "ADD")
    assert has_text(at, "What's the next thing you want to agree on?")
    options = [shown(o) for o in at.button_group(key="setup_item_name_2").options]
    assert options == ["Warranty months", "Delivery days"]


def finish_item_before_more(at) -> None:
    pick(at, "setup_direction_1", "LESS")
    say(at, "5200")
    say(at, "4800")
    say(at, "5000")


# --- R8: argument words, newest first, the chat-first practice screen ---


def test_arguments_have_a_visible_edit_action_and_cancelable_draft(backend) -> None:
    backend.arguments[4] = [
        argument(31, "I have data.", "LEAD", 1),
        argument(32, "I trained two people.", "BACKUP", 2),
    ]
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    assert popover_labels(at).count("Edit argument") == 2
    assert not has_text(at, "Main point")
    assert not has_text(at, "Backup point")
    at.button(key="add_argument_4").click().run()
    assert not [b for b in at.button if b.key == "add_argument_4"]
    at.text_area(key="new_argument_text_4").set_value("Draft").run()
    button_labelled(at, "Cancel", "new_argument_4").click().run()
    assert not at.button(key="add_argument_4").proto.disabled
    at.button(key="add_argument_4").click().run()
    assert at.text_area(key="new_argument_text_4").value == ""


def test_sidebar_and_overview_keep_the_backends_newest_first_order(backend) -> None:
    newest = {**SCENARIO, "id": 9, "title": "Newest"}
    middle = {**SCENARIO, "id": 7, "title": "Middle"}
    backend.scenarios = [newest, middle, SCENARIO]  # as GET /scenarios sends it
    at = run_app()
    keys = [b.key for b in at.sidebar.button if (b.key or "").startswith("nav_sc")]
    assert keys == ["nav_scenario_9", "nav_scenario_7", "nav_scenario_4"]
    # Next up is the newest; the grid keeps the order for the rest.
    cards = [b.key for b in at.button if (b.key or "").startswith("open_room_")]
    assert cards == ["open_room_9", "open_room_7", "open_room_4"]


def test_the_track_strip_shows_offer_and_change_then_the_legend(chat) -> None:
    at = run_app(attempt=12)
    assert not at.exception
    strip = [shown(uncolor(m.value)) for m in at.main.markdown]
    assert "Monthly salary 18,380 (+380)" in strip
    assert "Vacation days 12 days (no move)" in strip
    assert "● their offer ┆ your floor ▏target" in captions(at)
    assert any(details.label == "Show the track" for details in at.expander)
    # The strip, then the conversation, then quick replies and the slim bar.
    order = [
        index_of(at, "Monthly salary 18,380"),
        index_of(at, "Reply 2."),
        index_of(at, "Send a suggested reply"),
        index_of(at, "Decide on this offer"),
    ]
    assert order == sorted(order), texts(at)


def test_the_strip_before_the_first_round(backend) -> None:
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    assert has_text(at, "Send your first message below to start the negotiation.")
    assert not [c for c in captions(at) if c.startswith("● their offer")]


def test_round_one_shows_no_change_in_the_strip(backend) -> None:
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12)
    strip = [shown(uncolor(m.value)) for m in at.main.markdown]
    assert "Monthly salary 18,000" in strip


def test_salary_chat_shows_the_target_and_hides_a_sent_range_question(backend, mock):
    salary = {
        **SALARY,
        "start_value": 20000,
        "target_value": 25000,
        "walk_away_value": 23000,
    }
    backend.scenarios = [{**SCENARIO, "items": [salary, VACATION]}]
    sent = "Before we go further, what range do you have in mind?"
    rnd = round_(201, 12, 1, sent, (20000, 12))
    backend.attempts = [attempt(12, [rnd])]
    post = mock.post("/attempts/12/rounds").respond(201, json=rnd)
    at = run_app(attempt=12)

    assert has_text(at, "Monthly salary · Starting value 20,000 · Your target 25,000")
    assert has_text(at, "Their latest offer")
    tactics = at.button_group(key="tactic_12_1")
    assert "Ask for their range" not in tactics.options
    tactics.set_value("Ask for my target").run()
    assert body(post) == {
        "user_message": (
            "Could we agree on Monthly salary of 25,000, Vacation days of 18 days?"
        )
    }


def test_latest_offer_uses_each_items_direction_and_target(backend) -> None:
    fee = {
        **VACATION,
        "name": "Fee",
        "direction": "LESS",
        "start_value": 12,
        "target_value": 8,
        "walk_away_value": 10,
    }
    backend.scenarios = [{**SCENARIO, "items": [SALARY, fee]}]
    rounds = [
        round_(201, 12, 1, "Opening.", (21000, 10)),
        round_(202, 12, 2, "Counteroffer.", (20000, 8)),
    ]
    rounds[-1]["counterpart_offer"][1]["above_floor"] = True
    backend.attempts = [attempt(12, rounds)]
    at = run_app(attempt=12)
    assert not at.exception
    for label in (
        "Within your range",
        "Target reached",
        "Offer improved",
        "Offer got worse",
    ):
        assert has_text(at, label)
    assert has_text(at, "Mixed movement")
    assert any("2 of 10 rounds used" in value for value in htmls(at))
