"""The negotiation page in-process (AppTest) against a faked backend (respx).

Names, keys and sentences come from the UI contract in CLAUDE.md.

Dialogs: AppTest reruns the whole script, so the page keeps each dialog open
with a flag in st.session_state; the tests rely on that.
"""

import base64
import json
import re
from pathlib import Path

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
REAL_PNG = (Path(__file__).parent.parent / "static/avatars/preset-2.png").read_bytes()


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
    assert has_text(
        at, "Practice counterpart: scripted replies. It doesn't read your message yet."
    )


# --- the set-up chat ---

Q1 = "Let's set this up together. What are you negotiating? Give it a short name."
Q2 = "Who's on the other side?"
Q3 = "What kind of negotiation is it?"
Q4 = "What's the first thing you want to agree on?"
Q5 = "How is it measured?"
Q6 = "Do you want more of it, or less?"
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
    for answer in ("Rent renewal", "the landlord", "Purchase", "Less", "5,200"):
        assert has_text(at, answer)
    assert at.button(key="setup_create").label == "Create and open the room"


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
        "difficulty": "MEDIUM",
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
        "Set a date for the real talk",
        "Write your arguments",
        "Practise once",
        "Close a deal above your floor",
    ):
        assert has_text(at, words)
    # The first not-done step (no date yet) carries "Now".
    now = index_of(at, "Now")
    assert now < index_of(at, "Set a date for the real talk")
    assert has_text(at, "1 of 4 ready")


def test_arguments_empty_state(backend) -> None:
    at = run_app(scenario=4)
    assert not at.exception
    assert has_text(
        at,
        "No arguments yet. Write the two or three things you most want them to hear.",
    )


def test_add_argument_posts_exactly_text_and_priority(backend, mock) -> None:
    post = mock.post("/scenarios/4/arguments").respond(
        201, json=argument(31, "I have data.", "LEAD")
    )
    at = run_app(scenario=4)
    at.button(key="add_argument_4").click().run()
    at.text_area(key="new_argument_text_4").set_value("I have data.")
    at.button_group(key="new_argument_priority_4").set_value("LEAD")
    button_labelled(at, "Save", "new_argument_4").click().run()

    assert not at.exception
    assert body(post) == {"text": "I have data.", "priority": "LEAD"}
    assert has_text(at, "Argument added.")


def test_edit_argument_patches_only_what_changed(backend, mock) -> None:
    backend.arguments[4] = [argument(31, "Old text", "BACKUP")]
    patch = mock.patch("/arguments/31").respond(
        200, json=argument(31, "New text", "BACKUP")
    )
    at = run_app(scenario=4)
    at.text_area(key="edit_argument_text_31").set_value("New text")
    button_labelled(at, "Save", "edit_argument_31").click().run()

    assert not at.exception
    assert body(patch) == {"text": "New text"}
    assert has_text(at, "Argument saved.")


def test_delete_argument(backend, mock) -> None:
    backend.arguments[4] = [argument(31, "Gone soon")]
    delete = mock.delete("/arguments/31").respond(204)
    at = run_app(scenario=4)
    at.button(key="delete_argument_31").click().run()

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
    assert has_text(at, "Locked once you've practised") is locked


def test_edit_sends_only_the_changed_fields(backend, mock) -> None:
    backend.summaries[4] = summary(tries=1)
    patch = mock.patch("/scenarios/4").respond(
        200, json={**SCENARIO, "counterpart_role": "Director"}
    )
    at = run_app(scenario=4)
    at.button(key="edit_4").click().run()
    at.text_input(key="edit_role_4").set_value("Director")
    button_labelled(at, "Save changes").click().run()
    assert not at.exception
    assert body(patch) == {"counterpart_role": "Director"}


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
    assert pills.label == "Your arguments:"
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


# --- bar labels: merged when equal, staggered when close (R3) ---

LABEL = re.compile(r'data-pos="([\d.]+)" data-row="(\d+)"[^>]*>([^<]*)<')


def bar_label_rows(at) -> list[list[tuple[float, int, str]]]:
    """For every bar on the page: its labels as (position %, row, text)."""
    bars = []
    for html in htmls(at):
        labels = [(float(p), int(r), t) for p, r, t in LABEL.findall(html)]
        if labels:
            bars.append(labels)
    return bars


def scenario_with_floor(floor: float) -> dict:
    salary = {**SALARY, "walk_away_value": floor}
    return {**SCENARIO, "items": [salary, VACATION]}


def test_a_floor_on_the_start_shares_one_label(backend) -> None:
    backend.scenarios = [scenario_with_floor(SALARY["start_value"])]
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12)
    assert not at.exception
    salary_bar = bar_label_rows(at)[0]
    texts_on_bar = [t for _, _, t in salary_bar]
    assert "Now and your floor 18,000" in texts_on_bar
    assert "Now 18,000" not in texts_on_bar
    assert "Your floor 18,000" not in texts_on_bar


def test_a_floor_just_above_the_start_goes_on_a_second_line(backend) -> None:
    near = SALARY["start_value"] + 0.05 * (
        SALARY["target_value"] - SALARY["start_value"]
    )  # 5% of the way from now to the target
    backend.scenarios = [scenario_with_floor(near)]
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12)
    assert not at.exception
    labels = {t: (pos, row) for pos, row, t in bar_label_rows(at)[0]}
    now, floor = labels["Now 18,000"], labels["Your floor 18,150"]
    assert floor[0] - now[0] == pytest.approx(5.0)
    assert now[1] != floor[1]  # different lines


def test_no_label_row_holds_two_labels_closer_than_the_gap(backend) -> None:
    # A floor close to the start, a line on the target, and a fork's parent:
    # the cases that used to overlap.
    backend.scenarios = [scenario_with_floor(18100.0)]
    backend.summaries[4] = summary(
        best=[
            {"item_id": 9, "value": 18800.0, "above_floor": True},
            {"item_id": 10, "value": None, "above_floor": None},
        ]
    )
    backend.attempts = [
        attempt(12, [round_(201, 12, 1, "Hello."), round_(202, 12, 2, "More.")]),
        closed(11, 19200.0),
    ]
    backend.outcomes[11] = [
        outcome_row(SALARY, 19200.0, 19300.0, "LEFT_ON_TABLE"),
        outcome_row(VACATION, 18.0, 18.0, "REACHED_TARGET"),
    ]
    checked = 0
    for query in ({}, {"attempt": 12}, {"attempt": 11}):
        at = run_app(**query)
        assert not at.exception, query
        for labels in bar_label_rows(at):
            for row in {r for _, r, _ in labels}:
                positions = sorted(p for p, r, _ in labels if r == row)
                gaps = [b - a for a, b in zip(positions, positions[1:], strict=False)]
                assert all(g >= 22.0 for g in gaps), (query, labels)
            checked += 1
    assert checked >= 5


# --- nothing to accept before the first offer (R3) ---


def test_before_the_first_round_only_walk_away_is_offered(backend) -> None:
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, "Nothing on the table yet.")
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
    ("Set a date for the real talk", "A date turns practice into a plan."),
    ("Write your arguments", "Two or three points you want them to hear."),
    ("Practise once", "Say it out loud once before it counts."),
    ("Close a deal above your floor", "Proof you can get what you need."),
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
        at, "To change these, use Edit (before your first try)."
    )


def test_a_forks_parent_is_a_labelled_tick(backend) -> None:
    backend.attempts = [
        closed(11, 18800.0),
        closed(12, 20000.0, parent=11, forked_at=1),
    ]
    backend.outcomes[11] = outcome_for(18800.0)
    backend.outcomes[12] = outcome_for(20000.0)
    at = run_app(attempt=12)
    salary = bars(at)[0]
    assert ">Try 1 18,800<" in salary
    assert len(DOT.findall(salary)) == 1  # only this try's value is a dot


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


def test_setup_avatars_are_the_coach_and_the_profile_choice(backend) -> None:
    backend.profile = {**backend.profile, "avatar": "preset-3"}
    at = run_app(new=1)
    say(at, "Rent renewal")
    assert set(avatars(at, "assistant")) == {"/app/static/avatars/coach.png"}
    assert avatars(at, "user") == ["/app/static/avatars/preset-3.png"]


def test_practice_avatars_are_yours_and_their_initials(chat) -> None:
    chat.profile = {**chat.profile, "avatar": "preset-6"}
    at = run_app(attempt=12)
    assert not at.exception
    assert avatars(at, "user") == ["/app/static/avatars/preset-6.png"] * 2
    them = avatars(at, "assistant")
    assert len(them) == 2
    drawn = svg_text(them[0])
    assert ">M</text>" in drawn  # "my manager": the article is left out
    assert "#F6E3D6" in drawn  # peach


def test_an_uploaded_picture_is_the_avatar(backend) -> None:
    backend.profile = {**backend.profile, "avatar": "upload", "has_avatar_image": True}
    backend.avatar_image = REAL_PNG
    at = run_app(new=1)
    say(at, "Rent renewal")
    [mine] = avatars(at, "user")
    assert not mine.startswith(("/app/static", "data:image/svg"))
    assert backend.get_avatar.call_count >= 1


@pytest.mark.parametrize("image", [None, PNG])  # none (404), or not readable
def test_without_a_picture_the_avatar_is_the_initial(backend, image) -> None:
    backend.profile = {**backend.profile, "display_name": "roni", "avatar": "upload"}
    backend.avatar_image = image
    at = run_app(new=1)
    say(at, "Rent renewal")
    drawn = svg_text(avatars(at, "user")[0])
    assert ">R</text>" in drawn
    assert "#EDE8F5" in drawn  # lavender


def test_profile_save_sends_exactly_what_changed(backend, mock) -> None:
    patch = mock.patch("/profile").respond(
        200, json={**backend.profile, "display_name": "Roni", "avatar": "preset-3"}
    )
    at = run_app()
    at.text_input(key="profile_name").set_value("Roni")
    at.button_group(key="profile_avatar").set_value("preset-3")
    button_labelled(at, "Save", "profile_form").click().run()
    assert not at.exception
    assert body(patch) == {"display_name": "Roni", "avatar": "preset-3"}
    assert has_text(at, "Profile saved.")


def test_profile_pictures_are_the_eight_presets(backend) -> None:
    at = run_app()
    pictures = at.button_group(key="profile_avatar")
    assert pictures.options == [
        f"![{name}](/app/static/avatars/preset-{n}.png)"
        for n, name in enumerate(
            ["Circle", "Triangle", "Square", "Diamond", "Half moon", "Arch",
             "Three dots", "Plus"], 1,
        )
    ]  # fmt: skip
    assert pictures.value == "preset-1"  # the profile's choice


def test_profile_save_with_nothing_changed_makes_no_call(backend, mock) -> None:
    patch = mock.patch("/profile").respond(200, json=backend.profile)
    at = run_app()
    button_labelled(at, "Save", "profile_form").click().run()
    assert has_text(at, "Nothing to change yet.")
    assert patch.call_count == 0


def test_an_upload_too_large_is_said_in_a_sentence(backend, mock) -> None:
    detail = [
        {
            "loc": ["body", "file"],
            "msg": "That image is larger than 300 KB. Pick a smaller one.",
            "type": "avatar_too_large",
        }
    ]
    put = mock.put("/profile/avatar").respond(422, json={"detail": detail})
    at = run_app()
    at.file_uploader(key="profile_upload").set_value(
        ("big.png", PNG + b"\x00" * 400_000, "image/png")
    )
    button_labelled(at, "Save", "profile_form").click().run()
    assert not at.exception
    assert put.call_count == 1
    assert has_text(
        at, "Upload your own: That image is larger than 300 KB. Pick a smaller one."
    )
    assert not has_text(at, "Profile saved.")


# --- R6: examples ---

EXAMPLE = {
    **SCENARIO,
    "id": 1,
    "title": "Annual salary review",
    "is_example": True,
    "meeting_at": "2099-12-03T09:00:00Z",  # sooner than any user meeting below
}


def example_pills(at) -> int:
    """st.badge renders as Markdown: ":gray-badge[:material/school: Example]"."""
    return sum(1 for t in texts(at) if "-badge[" in t and "Example]" in t)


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
    after = texts(at)[index_of(at, "Next up") :]
    return next(t for t in after if t in titles)


def test_next_up_never_picks_an_example_when_a_user_scenario_exists(backend):
    # The example has the nearest meeting and the user's scenario has none:
    # the user's scenario is still next up.
    backend.scenarios = [EXAMPLE, SCENARIO]
    at = run_app()
    assert next_up_title(at, ["Annual salary review", "Salary review"]) == (
        "Salary review"
    )
    assert has_text(at, "Pick up where you left off.")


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
    assert has_text(at, "Less")  # the answer before it stays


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
