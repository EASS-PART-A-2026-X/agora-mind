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
    choose,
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


def test_sidebar_is_gone_and_the_top_bar_holds_only_logo_and_tabs(backend) -> None:
    # Note 2: the sidebar column is gone entirely. The preparation
    # checklist is gone too: no "N of 4 ready" and no step words anywhere
    # on the Overview. Round 2, note 6: the top bar holds only the plain
    # wordmark and the three tabs — no profile, no theme toggle.
    backend.summaries[4] = summary(
        steps={"date_set": True, "arguments": True, "practised": True}
    )
    at = run_app()
    assert not at.exception
    assert not has_text(at, "of 4 ready")
    for words in (
        "Set a date",
        "Add talking points",
        "Send a practice message",
        "Reach a deal you can accept",
    ):
        assert not has_text(at, words)
    assert not list(at.sidebar.button)
    assert not [b for b in at.button if b.key in ("nav_theme", "logo_button")]
    assert not [w for w in at.text_input if w.key == "profile_name"]
    assert not has_text(at, "Dark mode")
    assert any("AGORA MIND" in h for h in htmls(at))


# --- the set-up chat ---

Q1 = (
    "Let's set this up together. What are you negotiating? Give it a short "
    "name, like 'Raise talk' or 'Tutoring price'."
)
Q2 = (
    "Who are you negotiating with? Give their name, and what their role is — "
    "for example, your manager Tom, or Dana the seller."
)
Q3 = "What kind of negotiation is it?"
Q4 = (
    "What exactly are you trying to agree on? For example a price, a salary, "
    "an hourly rate, days off."
)
Q5 = "What kind of number is it?"
Q6 = "Is a higher number better for you?"
Q7 = "What is it now?"
Q8 = "And the number you're aiming for?"
Q9 = (
    "One more, and it's the one most people skip: what's the highest you'd "
    "still pay? Above it, you'd rather walk away."
)
Q9_MORE = (
    "One more, and it's the one most people skip: what's the lowest you'd "
    "still accept? Below it, you'd rather walk away."
)
Q10 = "Anything else on the table?"
FLOOR_CAPTION = "Your ceiling stays private. You'll see it on the track while you talk."
FLOOR_CAPTION_MORE = (
    "Your floor stays private. You'll see it on the track while you talk."
)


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


def test_setup_asks_one_question_at_a_time_in_order(backend) -> None:
    at = run_app(new=1)
    assert not at.exception
    assert has_text(at, Q1)
    assert not has_text(at, Q2)
    set_up_rent(at)
    positions = [index_of(at, q) for q in (Q1, Q2, Q3, Q4, Q5, Q6, Q7, Q8, Q9, Q10)]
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
    # No difficulty is sent at creation: it is chosen on "Before you start".
    assert has_text(at, "Before you start")
    assert at.button_group(key="intro_difficulty").value == "MEDIUM"


def test_picking_an_example_keeps_its_difficulty_role_and_traits(backend, mock) -> None:
    """Round 5: picking the EASY car example used to create a MEDIUM
    negotiation with no role and no traits — prefill dropped all three.
    The created scenario now carries the example's difficulty (so
    "Before you start" defaults to Easy · 3 rounds), its role and traits."""
    from test_sketch1 import EXAMPLE_CAR, EXAMPLE_FREELANCE, EXAMPLE_SALARY

    car = {
        **EXAMPLE_CAR,
        "counterpart_traits": ["Patient", "Knows the market"],
    }
    backend.scenarios = [EXAMPLE_SALARY, car, EXAMPLE_FREELANCE]
    created = {**car, "id": 5, "is_example": False}
    backend.scenarios.append(created)
    post = mock.post("/scenarios").respond(201, json=created)
    at = run_app(new=1)
    assert not at.exception
    at.button(key="setup_example_2").click().run()
    assert not at.exception
    assert has_text(at, "Here's the example, ready to review.")
    at.button(key="setup_create").click().run()
    assert not at.exception
    assert post.call_count == 1
    sent = body(post)
    assert sent["difficulty"] == "EASY"
    assert sent["counterpart_role"] == "Private seller"
    assert sent["counterpart_traits"] == ["Patient", "Knows the market"]
    assert has_text(at, "Before you start")
    assert at.button_group(key="intro_difficulty").value == "EASY"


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


def test_room_shows_no_preparation_steps(backend) -> None:
    # The preparation checklist is gone from the room too: the backend still
    # computes the steps, but the page never shows them.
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
        assert not has_text(at, words)
    assert not has_text(at, "of 4 ready")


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
    # No status bar: the write's notice is dropped, never shown as a bar.
    assert not has_text(at, "Argument added to your practice replies.")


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
    # No status bar: the write's notice is dropped, never shown as a bar.
    assert not has_text(at, "Argument saved.")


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
    # No status bar: the write's notice is dropped, never shown as a bar.
    assert not has_text(at, "Argument deleted.")


@pytest.mark.parametrize("tries", [0, 1])
def test_edit_with_tries_opens_a_copy_instead_of_the_editor(backend, tries):
    # With no tries the Edit button opens the editor, every field editable.
    # With tries it opens the "start a new negotiation" dialog instead: the
    # original and its tries are never edited in place.
    backend.summaries[4] = summary(tries=tries)
    at = run_app(scenario=4)
    at.button(key="edit_4").click().run()
    assert not at.exception
    if tries == 0:
        assert not at.selectbox(key="edit_kind_4").disabled
        assert not at.selectbox(key="edit_difficulty_4").disabled
        assert not at.text_input(key="edit_item_1_name_4").disabled
        assert not at.text_input(key="edit_title_4").disabled
        assert not has_text(at, "Start a new negotiation from this one")
    else:
        assert has_text(
            at,
            "This negotiation already has practice tries, so it can't be edited "
            "in place. Starting a new negotiation from it keeps the original "
            "and its tries exactly as they are.",
        )
        assert (
            at.button(key="edit_copy_4").label
            == "Start a new negotiation from this one"
        )
        assert not [w for w in at.selectbox if (w.key or "").startswith("edit_")]
        assert not [w for w in at.text_input if (w.key or "").startswith("edit_")]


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
    backend.summaries[4] = summary(tries=0)  # with tries, Edit copies instead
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
    # Round 5: the full track's summary sentence is gone — the per-item
    # badges already say whether each offer is within range, and the strip
    # already says whether anything moved. The bars and legends stay.
    assert not has_text(at, "2 of 2 offers are outside your acceptable range.")
    assert not has_text(at, "They moved on 1 of 2 items this round.")
    assert has_text(at, "How far their offer has moved toward your target")
    assert has_text(at, "Monthly salary +380")  # the chip under their reply
    assert has_text(at, "Vacation days, no move")


def test_first_round_shows_no_move_yet(backend) -> None:
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12)
    assert not at.exception
    assert count_text(at, "no move yet") == 2
    assert not has_text(at, "this round.")


@pytest.mark.parametrize(
    ("rounds_used", "round_shown"),
    [
        (6, "Round 7"),
        (7, "Round 8"),
        (9, "Round 10"),
    ],
)
def test_round_meter_shows_the_round_without_a_caption(
    backend, rounds_used, round_shown
) -> None:
    """Round 5: the "End whenever you're ready" / "N rounds left" captions
    are gone — the round meter beside "Round X of 10" already says how many
    rounds are left. The round itself and the meter stay."""
    rounds = [round_(300 + n, 12, n, f"m{n}") for n in range(1, rounds_used + 1)]
    # A HARD try (10 rounds), so rounds 8 and 10 exist at all.
    backend.attempts = [attempt(12, rounds, max_rounds=10)]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, round_shown)
    assert not has_text(at, "End whenever you're ready")
    assert not has_text(at, "rounds left")
    assert not has_text(at, "1 round left")


def test_ten_rounds_replace_the_input(backend) -> None:
    rounds = [round_(300 + n, 12, n, f"m{n}") for n in range(1, 11)]
    backend.attempts = [attempt(12, rounds, max_rounds=10)]  # a HARD try
    at = run_app(attempt=12)
    assert has_text(at, "That's 10 rounds. Accept the offer or walk away.")
    assert len(at.chat_input) == 0


def test_arguments_are_pills_lead_first_and_fill_the_input(chat, mock) -> None:
    chat.arguments[4] = [  # the backend's order: LEAD first
        argument(31, "Led the hosting migration.", "LEAD", 2),
        argument(32, "Mentored two new hires.", "BACKUP", 1),
    ]
    post = mock.post("/attempts/12/rounds").respond(
        201, json=round_(203, 12, 3, "Led the hosting migration.")
    )
    at = run_app(attempt=12)
    pills = at.button_group(key="argument_pick_12_2")
    assert pills.label == "Use one of your arguments"
    assert [p.replace("\\", "") for p in pills.options] == [
        "Led the hosting migration.",
        "Mentored two new hires.",
    ]
    pills.set_value(0).run()
    assert not at.exception
    # A pill fills the chat input — it never sends: nothing is posted yet,
    # and the text can be edited before it is sent.
    assert post.call_count == 0
    assert at.chat_input(key="reply_12").value == "Led the hosting migration."
    at.chat_input(key="reply_12").set_value("Led the hosting migration.").run()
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


# --- the outcome ---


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


def test_outcome_has_no_revealed_line(backend) -> None:
    """Round 2, note 17: the revealed-line section is gone — no "Their
    line" legend, no outcome bars at all, just the terms and the verdict."""
    backend.attempts = [closed(11, 19200.0)]
    backend.outcomes[11] = outcome_for(19200.0)
    at = run_app(attempt=11)
    assert not at.exception
    assert not has_text(at, "Revealed: where their line was")
    assert not has_text(at, "Their line")
    assert bars(at) == []
    assert has_text(at, "Terms at a glance")
    assert has_text(at, "You closed at 19,200.")


def test_outcome_headline_sentence_and_tree(backend) -> None:
    backend.attempts = [closed(11, 19200.0)]
    backend.outcomes[11] = outcome_for(19200.0)
    at = run_app(attempt=11)
    assert not at.exception
    assert has_text(at, "Try 1 · Deal after 3 rounds")
    assert has_text(at, "You closed at 19,200.")
    assert has_text(at, "2 of 2 items closed at or past your walk-away point.")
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
    # No status bar: the room simply shows without the deleted try.
    assert has_text(at, "The negotiation room")
    assert not has_text(at, "Try 1 · Medium · Deal · 3 rounds")
    assert not has_text(at, "Deleted Try 1.")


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
        "Try 1 · Medium · Deal · 3 rounds",
        "Try 3 · Medium · In progress · round 3 of 5",
        "Try 4 · Medium · In progress · round 2 of 5",
        "Try 2 · Medium · In progress · round 2 of 5",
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
        if not query:
            # Notes 4 and 11: the Overview shows no bars at all any more.
            assert page == []
            continue
        if query == {"attempt": 13}:
            # Round 2, note 17: the outcome shows no bars at all any more.
            assert page == []
            continue
        for html in page:
            seen += 1
            assert TAG.sub("", html).strip() == "", (query, html)
            assert "sessions" not in html  # the custom label stays out of HTML
        assert any('aria-label="Now 2, your floor 3, target 6' in h for h in page)
    assert seen >= 4


def test_the_outcome_legend_has_no_their_line(backend) -> None:
    """Round 2, note 17: the outcome's legend lists Now, the walk-away
    point and the target — no "Their line" mark any more."""
    backend.attempts = [closed(11, 19200.0)]
    backend.outcomes[11] = outcome_for(19200.0)
    at = run_app(attempt=11)
    assert not at.exception
    assert not [c for c in captions(at) if "Their line" in c]
    assert bars(at) == []


def test_the_overview_legend_names_the_best(backend) -> None:
    # Notes 4 and 11: the Overview no longer shows the "Your numbers"
    # bars or a Best legend — the best value lives in the room and the
    # outcome, whose legends have their own tests.
    backend.summaries[4] = summary(
        best=[
            {"item_id": 9, "value": 18800.0, "above_floor": False},
            {"item_id": 10, "value": None, "above_floor": None},
        ]
    )
    at = run_app()
    assert not at.exception
    assert bars(at) == []
    assert not [c for c in captions(at) if "Best" in c]


def test_your_numbers_has_ticks_and_no_legend(backend) -> None:
    at = run_app(scenario=4)
    assert not at.exception
    assert len(bars(at)) == 2
    assert not [c for c in captions(at) if "▏Now" in c]


# --- nothing to accept before the first offer (R3, note 9) ---


def test_before_the_first_round_no_walk_away_is_offered(backend) -> None:
    # Note 9: Walk away stays hidden until at least one round exists.
    backend.attempts = [attempt(12, [])]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, "Their starting terms are on the table")
    assert not [b for b in at.button if b.key == "walk_12"]
    assert not [b for b in at.button if b.key == "accept_12"]


def test_walk_away_appears_once_a_round_exists(backend) -> None:
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12)
    assert not at.exception
    assert at.button(key="walk_12").label == "Walk away"


# --- R5: every negotiation card opens the room as a whole ---

OTHER_SCENARIO = {**SCENARIO, "id": 7, "title": "Car *purchase*", "kind": "PURCHASE"}


def test_every_card_is_one_button_named_open_title(backend) -> None:
    backend.scenarios = [SCENARIO, OTHER_SCENARIO]  # 7 is next up (the newest)
    # Round 4: the user's own cards live under My negotiations, not on the
    # home screen — the home screen is the hero and the practice choice.
    # Each row there has one action button ("Start" before the first try).
    at = run_app(negotiations=1)
    assert not at.exception
    names = {b.key: shown(b.label) for b in at.button if "neg_action_" in (b.key or "")}
    assert names == {"neg_action_7": "Start", "neg_action_4": "Start"}
    assert not [b for b in at.button if shown(b.label) == "Open the room"]


@pytest.mark.parametrize("sid", [4, 7])
def test_clicking_a_card_opens_its_room(backend, sid) -> None:
    backend.scenarios = [SCENARIO, OTHER_SCENARIO]
    at = run_app(negotiations=1)
    at.button(key=f"neg_action_{sid}").click().run()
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
def test_no_preparation_steps_are_shown_anywhere(backend, query) -> None:
    # The preparation checklist is dropped: its words appear on no screen.
    backend.summaries[4] = summary(steps={"date_set": True, "practised": True})
    at = run_app(**query)
    assert not at.exception
    for words, _why in STEP_WORDS:
        assert not has_text(at, words)
    assert not has_text(at, "of 4 ready")
    assert not has_text(at, "Done")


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
        if query == {"attempt": 13}:
            # Round 2, note 17: the outcome shows no bars any more.
            assert bars(at) == []
            continue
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
    assert seen >= 4


def test_your_numbers_says_how_to_change_them(backend) -> None:
    at = run_app(scenario=4)
    assert index_of(at, "Your numbers") < index_of(
        at, "Use Edit to change your numbers or make a copy."
    )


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


# Round 2, note 6: the profile menu is gone — no username, avatar icon
# or theme toggle in the top bar — so the avatar picker and display-name
# tests that lived here were deleted with it. The chat avatars (the
# user's preset and the counterpart's initials) are still tested above.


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
    # The Overview's practice cards are the examples themselves, in
    # their own words. Round 4: the user's own card lives under
    # My negotiations, not on the home screen — and carries no Example
    # badge there either.
    backend.scenarios = [EXAMPLE, SCENARIO]
    at = run_app()
    assert not at.exception
    assert has_text(at, "ASK FOR A RAISE")
    assert not has_text(at, "Your negotiations")
    assert example_pills(at) == 0  # the practice cards carry no badge
    at = run_app(negotiations=1)
    assert has_text(at, "Salary review")
    # Only the example row carries a badge; the user's card has none.
    assert example_pills(at) == 1


def test_the_room_header_says_example(backend) -> None:
    backend.scenarios = [EXAMPLE, SCENARIO]
    assert example_pills(run_app(scenario=1)) == 1
    assert example_pills(run_app(scenario=4)) == 0


def test_overview_lists_the_users_negotiations_not_the_examples(backend):
    # The "Next up" card is gone (note 4). Round 4: the "Your negotiations"
    # block is gone from the home screen too — the Overview shows only the
    # practice choice (the examples), and the user's own negotiations live
    # under My negotiations. Examples never appear in the user's list.
    backend.scenarios = [EXAMPLE, SCENARIO]
    at = run_app()
    assert not at.exception
    assert has_text(at, "What do you want to practise?")
    assert not has_text(at, "Your negotiations")
    assert not has_text(at, "Next up")
    assert not [b for b in at.button if (b.key or "").startswith("open_room_")]
    at = run_app(negotiations=1)
    assert has_text(at, "Salary review")
    assert at.button(key="neg_action_4")


def test_overview_with_only_examples_has_no_negotiations_section(backend) -> None:
    backend.scenarios = [EXAMPLE, {**EXAMPLE, "id": 2, "title": "Buying a car"}]
    at = run_app()
    assert not at.exception
    assert has_text(at, "What do you want to practise?")
    assert not has_text(at, "Your negotiations")
    assert not [b for b in at.button if (b.key or "").startswith("open_room_")]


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
    assert at.button(key="setup_create")


def test_the_draft_card_has_no_difficulty_picker(backend) -> None:
    # Difficulty is no longer chosen at creation: the review card has no
    # picker — it is picked on "Before you start" instead. No "change
    # something" button: the card is edited in place.
    at = run_app(new=1)
    to_draft(at)
    keys = {w.key for w in [*at.button, *at.button_group]}
    assert "setup_change" not in keys
    assert not [g for g in at.button_group if g.key == "draft_difficulty"]
    assert at.text_input(key="draft_title").value == "Flat lease"
    assert at.text_input(key="draft_counterpart").value == "the landlord"
    assert at.button_group(key="draft_kind").value == "PURCHASE"
    [table] = at.data_editor
    assert list(table.value.columns) == [
        "Item", "Unit", "Now", "Walk-away", "Your target",
    ]  # fmt: skip


def test_the_intro_picks_the_difficulty(backend, mock) -> None:
    # Difficulty is chosen only on "Before you start" — and with it the
    # number of rounds: Easy 3, Medium 5, Hard 10. Creating the scenario
    # opens the intro, and entering the chat creates the try.
    post = mock.post("/scenarios").respond(201, json=SCENARIO)
    backend.scenarios = [SCENARIO]
    at = run_app(new=1)
    to_draft(at)
    at.button(key="setup_create").click().run()
    assert not at.exception
    assert has_text(at, "Before you start")
    pills = at.pills(key="intro_difficulty")
    assert pills.value == "MEDIUM"
    assert [shown(o) for o in pills.options] == [
        "Easy · 3 rounds",
        "Medium · 5 rounds",
        "Hard · 10 rounds",
    ]
    assert "difficulty" not in body(post)
    at.button(key=f"enter_practice_{SCENARIO['id']}").click().run()
    assert not at.exception
    assert has_text(at, "Send your first message below to start the negotiation.")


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
    # No difficulty is sent at creation: it is picked on "Before you start".


def test_a_draft_table_edit_the_backend_refuses_is_said_under_it(backend) -> None:
    backend.check_item.mock(side_effect=realistic_check)
    at = run_app(new=1)
    to_draft(at)
    calls = backend.check_item.call_count
    at.session_state["draft_items"] = {
        "edited_rows": {0: {"Walk-away": 6000}},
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


def test_no_practice_level_before_the_first_try(backend, mock) -> None:
    # Practice level is dropped: no level pills on the room, and the
    # difficulty stays editable in the Edit dialog while there are no tries.
    patch = mock.patch("/scenarios/4").respond(
        200, json={**SCENARIO, "difficulty": "HARD"}
    )
    at = run_app(scenario=4)
    assert not has_text(at, "Practice level")
    assert not has_text(at, "How tough")
    assert not [g for g in at.button_group if g.key == "level_4"]
    at.button(key="edit_4").click().run()
    # No .run() between choosing and saving: the dialog is a form, and a
    # form widget's new value only reaches the app on submit.
    choose(at.selectbox(key="edit_difficulty_4"), "Hard", ("HARD",))
    button_labelled(at, "Save changes").click().run()
    assert not at.exception
    assert body(patch) == {"difficulty": "HARD"}


def test_no_practice_level_after_a_try(backend) -> None:
    backend.summaries[4] = summary(tries=1)
    at = run_app(scenario=4)
    assert not has_text(at, "Practice level")
    assert not has_text(at, "Locked so your tries stay comparable.")
    assert not [b for b in at.button if b.key == "other_level_4"]
    assert not [g for g in at.button_group if g.key == "level_4"]


def test_edit_with_tries_copies_at_the_same_level(backend, mock) -> None:
    # Edit on a negotiation with tries copies it at the SAME difficulty —
    # there is no level picker any more — and opens the copy for editing.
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
    assert body(route) == {"difficulty": "MEDIUM"}  # the same level, not a new one
    assert at.query_params["scenario"] == "8"  # the copy's room
    assert not at.selectbox(key="edit_kind_8").disabled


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


def test_the_sidebar_lists_no_scenarios(backend) -> None:
    # The sidebar is no longer the navigation: it keeps only the profile,
    # the appearance toggle and the analytics note. Scenario entries — and
    # their Example badges — live on the Overview cards and My negotiations.
    backend.scenarios = [EXAMPLE, SCENARIO]
    at = run_app()
    assert not [b for b in at.sidebar.button if (b.key or "").startswith("nav_")]
    assert not [c for c in at.sidebar.caption if "Example" in shown(c.value)]
    assert not has_text(at, "no date · 0 of 4 ready")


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


def test_the_overview_shows_the_draft(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent *renewal*")
    at.button(key="nav_home").click().run()  # the draft lives on the Overview
    # Home mid-creation asks first: No stays, Yes deletes the draft.
    assert has_text(
        at,
        "Are you sure you want to leave? Everything you created will be deleted.",
    )
    at.button(key="leave_home_no").click().run()
    assert has_text(at, Q2)
    assert backend.draft is not None
    at.button(key="nav_home").click().run()
    at.button(key="leave_home_yes").click().run()
    assert backend.draft is None
    assert not [b for b in at.button if b.key == "overview_draft"]
    backend.draft = {"answers": {"items": [{}]}, "log": [], "step": "title"}
    assert (
        shown(run_app().button(key="overview_draft").label)
        == "Continue setup · New negotiation"
    )
    backend.draft = None
    assert not [b for b in run_app().button if b.key == "overview_draft"]


def test_a_draft_that_is_not_a_set_up_is_ignored(backend) -> None:
    backend.draft = {"something": "else"}
    at = run_app(new=1)
    assert not at.exception
    assert not [b for b in at.button if b.key == "overview_draft"]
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
    assert has_text(at, Q1) and not has_text(at, "the landlord")


def test_the_overview_draft_continues_without_asking(backend) -> None:
    make_draft(backend)
    at = run_app()
    at.button(key="overview_draft").click().run()
    assert not at.exception
    assert not has_text(at, "Continue your draft or start over?")
    assert has_text(at, "the landlord") and has_text(at, Q3)


def test_new_negotiation_in_the_same_session_asks_too(backend) -> None:
    # Home mid-creation asks first: No stays in the set-up, Yes leaves and
    # deletes the draft — so the draft is gone from the Overview.
    at = run_app(new=1)
    say(at, "Rent renewal")
    at.button(key="nav_home").click().run()
    assert has_text(
        at,
        "Are you sure you want to leave? Everything you created will be deleted.",
    )
    at.button(key="leave_home_no").click().run()
    assert has_text(at, Q2)
    assert backend.draft is not None
    at.button(key="nav_home").click().run()
    at.button(key="leave_home_yes").click().run()
    assert backend.draft is None
    assert not [b for b in at.button if b.key == "overview_draft"]
    assert has_text(at, "What do you want to practise?")


def test_leaving_before_the_first_answer_asks_too(backend) -> None:
    # Round 4: a fresh set-up with no answer yet still asks — the set-up
    # itself is work in progress, not only its answers.
    at = run_app(new=1)
    assert has_text(at, Q1)
    at.button(key="nav_home").click().run()
    assert has_text(
        at,
        "Are you sure you want to leave? Everything you created will be deleted.",
    )
    at.button(key="leave_home_no").click().run()
    assert has_text(at, Q1)
    at.button(key="nav_home").click().run()
    at.button(key="leave_home_yes").click().run()
    assert has_text(at, "What do you want to practise?")


def test_leaving_for_my_negotiations_mid_creation_asks_too(backend) -> None:
    # Round 4: every tab asks, not only Home — "My negotiations" used to
    # navigate away with no dialog and no way back to the draft.
    at = run_app(new=1)
    say(at, "Rent renewal")
    at.button(key="nav_negotiations").click().run()
    assert has_text(
        at,
        "Are you sure you want to leave? Everything you created will be deleted.",
    )
    at.button(key="leave_home_no").click().run()
    assert has_text(at, Q2)
    assert backend.draft is not None
    at.button(key="nav_negotiations").click().run()
    at.button(key="leave_home_yes").click().run()
    assert backend.draft is None
    assert at.query_params["negotiations"] == "1"
    assert has_text(at, "My negotiations")


def test_undo_back_to_no_answers_deletes_the_draft(backend) -> None:
    at = run_app(new=1)
    say(at, "Rent renewal")
    assert backend.draft is not None
    undo(at)
    assert backend.draft is None
    assert not [b for b in at.button if b.key == "overview_draft"]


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
    # Create opens "Before you start": the try is created from there.
    assert has_text(at, "Before you start")
    assert backend.create_attempt.call_count == 0
    at.button(key="enter_practice_5").click().run()
    assert not at.exception
    assert backend.create_attempt.calls.last.request.url.path == "/scenarios/5/attempts"
    new_id = backend.attempts[-1]["id"]
    assert at.query_params["attempt"] == str(new_id)
    # Round 5: the coach's tip is gone — the quick replies are already
    # right there under the chat instead. The try still opens on the chat.
    tip = "Tip: use Manage saved arguments to turn your own points into quick replies."
    assert not has_text(at, tip)
    assert has_text(at, "Use a suggested opening")
    # A try started from the room has no tip either.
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
    assert has_text(at, "Before you start")
    at.button(key="enter_practice_5").click().run()
    assert not at.exception
    # The try was not created, so the intro stays and says why.
    assert has_text(at, "Before you start")
    assert backend.create_attempt.call_count == 1
    assert has_text(
        at, "Something went wrong (HTTP 500). Reload the page and try again."
    )


# --- R8: suggestions under the item question ---


@pytest.mark.parametrize(
    ("kind", "names"),
    [
        ("JOB_TERMS", ["Salary", "Days off", "Remote days", "Bonus"]),
        ("PURCHASE", ["Price", "Delivery days"]),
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
    assert options == ["Delivery days"]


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


def test_overview_keeps_the_backends_newest_first_order(backend) -> None:
    newest = {**SCENARIO, "id": 9, "title": "Newest"}
    middle = {**SCENARIO, "id": 7, "title": "Middle"}
    backend.scenarios = [newest, middle, SCENARIO]  # as GET /scenarios sends it
    # Round 4: the user's cards live under My negotiations; the list there
    # keeps the backend's newest-first order.
    at = run_app(negotiations=1)
    # The sidebar lists no scenarios any more.
    assert not [b for b in at.sidebar.button if (b.key or "").startswith("nav_")]
    assert (
        index_of(at, "Newest") < index_of(at, "Middle") < index_of(at, "Salary review")
    )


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
        index_of(at, "Use a suggested reply"),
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
    assert has_text(at, "Where things stand now")
    tactics = at.button_group(key="tactic_12_1")
    assert "Ask for their range" not in tactics.options
    message = "Could we agree on Monthly salary of 25,000, Vacation days of 18 days?"
    tactics.set_value("Ask for my target").run()
    # A pill fills the chat input, it never sends: nothing is posted yet,
    # and the text can be edited before it is sent.
    assert post.call_count == 0
    assert at.chat_input(key="reply_12").value == message
    at.chat_input(key="reply_12").set_value(message).run()
    assert body(post) == {"user_message": message}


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
    assert any("2 of 5 rounds used" in value for value in htmls(at))


def test_resume_dialog_lists_active_tries_with_round_and_last_reply(backend) -> None:
    backend.attempts = [
        attempt(11, [round_(204, 11, 1, "Done.", (19000.0, 14.0))], status="DEAL"),
        attempt(
            12,
            [
                round_(201, 12, 1, "Hello.", (18000.0, 12.0)),
                round_(202, 12, 2, "More please.", (18380.0, 12.0)),
            ],
        ),
        attempt(13, [round_(203, 13, 1, "Hi there.", (18000.0, 12.0))]),
    ]
    at = run_app(scenario=4)
    assert not at.exception
    at.button(key="continue_4").click().run()
    assert not at.exception
    # Only the active tries, newest first, with their round and last reply.
    assert has_text(at, "Try 3 · Resume at round 2")
    assert has_text(at, "Try 2 · Resume at round 3")
    assert not has_text(at, "Try 1 · Resume")
    assert has_text(at, "Round 3 of 5")
    assert has_text(at, "Round 2 of 5")
    assert has_text(at, "Latest offer: Monthly salary 18,380, Vacation days 12 days")
    assert has_text(at, "They said: Reply 2.")
    assert has_text(at, "Last message: More please.")
    assert has_text(at, "See all tries")
    at.button(key="resume_all_tries_4").click().run()
    assert not at.exception
    assert at.query_params["scenario"] == "4"
    assert at.query_params["view"] == "tries"


def test_resuming_a_try_from_the_dialog_goes_straight_to_the_chat(backend) -> None:
    backend.attempts = [
        attempt(
            12,
            [
                round_(201, 12, 1, "Hello.", (18000.0, 12.0)),
                round_(202, 12, 2, "More please.", (18380.0, 12.0)),
            ],
        )
    ]
    at = run_app(scenario=4)
    at.button(key="continue_4").click().run()
    at.button(key="resume_try_12").click().run()
    assert not at.exception
    assert at.query_params["attempt"] == "12"
    assert not has_text(at, "Before you start")
    assert at.chat_input(key="reply_12")


def test_resume_with_rounds_skips_the_intro(backend) -> None:
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12, enter_practice=False)
    assert not at.exception
    assert not has_text(at, "Before you start")
    assert not has_text(at, NOTE)
    assert has_text(at, "Reply 1.")
    assert at.chat_input(key="reply_12")


def test_round_one_panel_names_the_status_quo_and_accept_is_disabled(
    backend,
) -> None:
    backend.attempts = [attempt(12, [round_(201, 12, 1, "Hello.")])]
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, "Where things stand now")
    assert not has_text(at, "Their latest offer")
    assert not has_text(at, "Outside your acceptable range")
    assert not has_text(at, "Some terms fall short of your walk-away point.")
    # Round 5: no "Current terms" badge under the round-1 reply — the
    # per-item chips already show the start values, and the panel beside
    # the chat says where things stand. The chips themselves stay.
    assert not has_text(at, "Current terms")
    assert has_text(at, "Monthly salary 18,000")
    assert at.button(key="accept_12").proto.disabled


def test_a_moved_offer_keeps_their_latest_offer_and_accept(chat) -> None:
    at = run_app(attempt=12)
    assert not at.exception
    assert has_text(at, "Their latest offer")
    assert has_text(at, "Outside your acceptable range")
    assert not at.button(key="accept_12").proto.disabled
