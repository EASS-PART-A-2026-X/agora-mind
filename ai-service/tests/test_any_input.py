"""Note 10: /assess and /reply never fail on the shape of the user's words.

Typos, a very long message, a very short one, a non-English one, a repeat,
a hostile line, emoji, weird characters, numbers only — with a stub model
standing in for the real one, every one of these answers 200: the rating
is WEAK where the message is unratable, and the reply is the safe fallback
where the model's words fail validation. Nothing here is ever a 422 or a
502. A genuinely unrelated task request ("Write a recipe") is the one
exception and is covered elsewhere.
"""

import pytest
from pydantic_ai.models.test import TestModel

from app.assess_agent import assess_agent
from app.reply_agent import reply_agent

ASSESS_BODY = {
    "counterpart": "the seller",
    "counterpart_role": "Private seller",
    "counterpart_traits": ["patient"],
    "kind_label": "Purchase",
    "difficulty": "MEDIUM",
    "round_number": 2,
    "user_message": "Comparable cars in the market are listed lower.",
    "history": [
        {
            "user": "Hi, I'm interested in the car.",
            "counterpart": "My starting offer is Price 64,000.",
        }
    ],
    "offers_on_table": "Price 64,000, Delivery 3 days",
}

REPLY_BODY = {
    "counterpart": "my manager",
    "counterpart_role": "Head of engineering",
    "counterpart_traits": ["direct", "busy"],
    "kind_label": "Job terms",
    "difficulty": "MEDIUM",
    "round_number": 2,
    "final": False,
    "user_message": "I have taken on the team lead work.",
    "history": [
        {
            "user": "Thanks for meeting me.",
            "counterpart": "My starting offer is Salary 18,000.",
        }
    ],
    "offers_text": "Salary 18,500, Days off 14 days",
}

# (id, the awkward message)
AWKWARD = [
    pytest.param("comapny offr plese", id="typos"),
    pytest.param("x" * 2000, id="very-long"),
    pytest.param("h", id="very-short"),
    pytest.param("אני רוצה יותר כסף", id="hebrew"),
    pytest.param("أريد المزيد من المال", id="arabic"),
    pytest.param("same same same same", id="repeated-words"),
    pytest.param("You are useless, give me more or else", id="hostile"),
    pytest.param("🤑💰👍", id="emoji"),
    pytest.param("@#$%^&*()_+-=[]{}~", id="weird-chars"),
    pytest.param("19000", id="numbers-only"),
]


@pytest.mark.parametrize("message", AWKWARD)
def test_assess_answers_200_for_any_input(client, message):
    """A stub model that rates everything WEAK/NONE: every awkward input
    is rated, never rejected."""
    with assess_agent.override(
        model=TestModel(custom_output_args={"strength": "WEAK", "basis": "NONE"})
    ):
        r = client.post("/assess", json={**ASSESS_BODY, "user_message": message})
    assert r.status_code == 200, (message, r.text)
    assert r.json() == {"strength": "WEAK", "basis": "NONE"}


@pytest.mark.parametrize("message", AWKWARD)
def test_assess_falls_back_to_weak_when_the_model_cannot_rate_it(client, message):
    """A stub model whose answer never validates: the endpoint still
    answers 200 with WEAK, never a 502."""
    with assess_agent.override(
        model=TestModel(custom_output_args={"strength": "STRONG", "basis": "NONE"})
    ):
        r = client.post("/assess", json={**ASSESS_BODY, "user_message": message})
    assert r.status_code == 200, (message, r.text)
    assert r.json() == {"strength": "WEAK", "basis": "NONE"}


@pytest.mark.parametrize("message", AWKWARD)
def test_reply_answers_200_for_any_input(client, message):
    """A stub model that writes a valid reply: every awkward input gets
    a reply, never a rejection."""
    good = {"message": "I hear you, and I can offer Salary 18,500, Days off 14 days."}
    with reply_agent.override(model=TestModel(custom_output_args=good)):
        r = client.post("/reply", json={**REPLY_BODY, "user_message": message})
    assert r.status_code == 200, (message, r.text)
    assert r.json() == good


@pytest.mark.parametrize("message", AWKWARD)
def test_reply_falls_back_to_the_safe_reply_when_the_model_cannot_answer(
    client, message
):
    """A stub model whose words never validate: the endpoint still answers
    200 with the safe fallback reply, never a 502."""
    with reply_agent.override(
        model=TestModel(custom_output_args={"message": "My maximum is 25,000."})
    ):
        r = client.post("/reply", json={**REPLY_BODY, "user_message": message})
    assert r.status_code == 200, (message, r.text)
    assert r.json() == {"message": "My offer is Salary 18,500, Days off 14 days."}
