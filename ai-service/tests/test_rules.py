"""The rule helpers shared by the validators and the evaluators."""

import pytest

from app.numbers import invented_numbers, numbers_in
from app.rules import ends_with_final_line, forbidden_words, sentence_count


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Salary 19,500", {19500.0}),
        ("Salary 19500", {19500.0}),
        ("about 19.5k", {19500.0}),
        ("18k or 1.5k", {18000.0, 1500.0}),
        ("12.5 and 7.5%", {12.5, 7.5}),
        ("Days off 14 days, Bonus 1,000,000.", {14.0, 1000000.0}),
        ("18 kids", {18.0}),
        ("no numbers here", set()),
    ],
)
def test_numbers_in(text, expected):
    assert numbers_in(text) == expected


def test_the_same_value_written_differently_is_not_invented():
    offers = "Salary 19,500, Days off 14 days"
    assert invented_numbers("I can do 19500 and 14 days.", offers) == []
    assert invented_numbers("I can do 19.5k.", offers) == []
    assert invented_numbers("I can do 20,000.", offers) == [20000.0]


def test_extra_allowed_numbers():
    assert invented_numbers("2 of your 3 points", "", extra=range(11)) == []


def test_forbidden_words_whole_words_any_case():
    assert forbidden_words("That is my LIMIT.", "Salary 19,500") == ["limit"]
    assert forbidden_words("My limits are clear.", "Salary 19,500") == ["limit"]
    assert forbidden_words("Unlimited coffee.", "Salary 19,500") == []
    assert forbidden_words("Hidden costs, maximum effort, ceiling.", "x 1") == [
        "ceiling",
        "hidden",
        "maximum",
    ]


def test_a_forbidden_word_in_the_offers_is_allowed():
    assert forbidden_words("Your credit limit is 5,000.", "Credit limit 5,000") == []
    assert forbidden_words("3 ceiling tiles it is.", "Tiles 3 ceiling tiles") == []
    # Only the words the offers use: another one is still forbidden.
    assert forbidden_words("A hidden credit limit.", "Credit limit 5,000") == ["hidden"]


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("One.", 1),
        ("One. Two.", 2),
        ("One. Two! Three?", 3),
        ("I can do 4.5 hours and 7.5% today.", 1),
        ("No full stop at the end", 1),
        ("Wait... really?", 2),
        ("", 0),
    ],
)
def test_sentence_count(text, count):
    assert sentence_count(text) == count


def test_final_line():
    assert ends_with_final_line("My offer is 5. This is as far as I can go.")
    assert ends_with_final_line("This is as far as I can go.  ")
    assert not ends_with_final_line("This is as far as I can go. Or is it?")


# --- Round 4: round 1 never states the terms ---


def _round1_request(**overrides):
    from app.schemas import ReplyRequest

    body = {
        "counterpart": "the seller",
        "kind_label": "Purchase",
        "difficulty": "MEDIUM",
        "round_number": 1,
        "final": False,
        "user_message": "Could we agree on Price of 54,000?",
        "history": [],
        "offers_text": "Price 62,000",
    }
    body.update(overrides)
    return ReplyRequest.model_validate(body)


def test_round_1_must_not_state_the_terms():
    from app.rules import reply_problems

    request = _round1_request()
    assert reply_problems("My offer is Price 62,000.", request) != []
    assert (
        reply_problems("62,000 is the price, and the car was just serviced.", request)
        != []
    )
    # A substantive reply that answers the point passes.
    assert (
        reply_problems(
            "The price reflects the recent service — what did you have in mind?",
            request,
        )
        == []
    )


def test_round_2_may_state_the_offer():
    from app.rules import reply_problems

    request = _round1_request(round_number=2, reaction="HEARD")
    assert (
        reply_problems("I hear you, and my offer stays at Price 62,000.", request) == []
    )


def test_round_1_fallback_never_states_the_terms():
    from app.reply_agent import fallback_reply

    assert fallback_reply(_round1_request()) == (
        "I hear your point. What change are you proposing?"
    )
    assert fallback_reply(_round1_request(round_number=2)) == (
        "My offer is Price 62,000."
    )


def test_round_1_holds_the_terms_for_any_kind():
    from app.reply_agent import holding_terms

    assert holding_terms(_round1_request())
    assert holding_terms(_round1_request(kind_label="Job terms"))
    assert not holding_terms(_round1_request(round_number=2, reaction="NONE"))
    assert holding_terms(_round1_request(round_number=2, reaction="HELD"))
