import json
import re
from types import SimpleNamespace

import pytest
from pydantic_ai.models import ModelRequestContext, ModelRequestParameters
from pydantic_ai.output import OutputObjectDefinition

from app.feedback_agent import constrain_round_count
from app.reply_agent import spoken_offer
from app.schemas import FeedbackOutput


@pytest.mark.parametrize(
    ("terms", "expected"),
    [
        ("Days off 1 day", "I can offer 1 day off"),
        ("Days off 2.5 days", "I can offer 2.5 days off"),
        ("Support 12 months", "My offer for the support is 12 months"),
        ("Salary 18,500, PTO 10 days", "My offer is Salary 18,500, PTO 10 days"),
        ("Plan 2 rate 5%", "My offer is Plan 2 rate 5%"),
    ],
)
def test_spoken_terms_keep_the_quantity_and_subject(terms, expected):
    assert spoken_offer(terms) == expected


def test_native_feedback_schema_is_specific_to_each_request():
    output = OutputObjectDefinition(json_schema=FeedbackOutput.model_json_schema())
    request = ModelRequestContext(
        model=None,
        messages=[],
        model_settings=None,
        model_request_parameters=ModelRequestParameters(output_object=output),
    )
    for count in (2, 1, 10):
        ctx = SimpleNamespace(
            deps=SimpleNamespace(
                rounds=[
                    SimpleNamespace(number=i + 1, user_message=f"Request {i}.")
                    for i in range(count)
                ]
            )
        )
        updated = constrain_round_count(ctx, request).model_request_parameters
        rounds = updated.output_object.json_schema["properties"]["rounds"]
        assert rounds["minItems"] == rounds["maxItems"] == count
        assert "items" not in rounds
        for i, entry in enumerate(rounds["prefixItems"]):
            assert entry["properties"]["number"] == {"const": i + 1}
            assert entry["properties"]["note"]["enum"] == [f"Request {i}."]
    assert output.json_schema["properties"]["rounds"]["maxItems"] == 10


def test_feedback_rejects_evidence_from_the_wrong_player_turn(monkeypatch):
    from pydantic_ai import ModelRetry

    from app.feedback_agent import check_feedback
    from app.schemas import FeedbackRequest

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    request = FeedbackRequest(
        counterpart="Manager",
        kind_label="Job terms",
        difficulty="EASY",
        outcome="NO_DEAL",
        items=[
            dict(
                name="Leave",
                direction="MORE",
                now_text="0",
                floor_text="1",
                target_text="2",
                verdict="NO_DEAL",
            )
        ],
        rounds=[
            dict(number=1, user_message="I need Friday off."),
            dict(number=2, user_message="I can cover Monday in exchange."),
        ],
    )
    output = FeedbackOutput(
        rounds=[
            dict(number=i, tactic="TRADE", note=request.rounds[1].user_message)
            for i in (1, 2)
        ],
        strengths=["You offered a swap."],
        next_try="Discuss coverage.",
    )
    ctx = SimpleNamespace(deps=request)
    with pytest.raises(ModelRetry, match="round 1"):
        check_feedback(ctx, output)
    output.rounds[0].note = request.rounds[0].user_message
    output.rounds[0].tactic = "OTHER"
    result = check_feedback(ctx, output)
    assert result.rounds[0].note == "You told the counterpart: “I need Friday off.”"
    assert (
        result.rounds[1].note
        == "You offered an exchange: “I can cover Monday in exchange.”"
    )


def test_local_counterpart_retries_a_generic_response_to_a_detailed_request():
    from pydantic_ai import ModelRetry

    from app.reply_agent import LocalReaction, check_conversation
    from app.schemas import ReplyRequest

    body = ReplyRequest(
        counterpart="Printer",
        kind_label="Purchase",
        difficulty="EASY",
        round_number=1,
        final=False,
        offers_text="Rush fee 200",
        user_message="Could I collect the posters myself to avoid the courier?",
    )
    ctx = SimpleNamespace(deps=body)
    with pytest.raises(ModelRetry, match="concrete word"):
        check_conversation(
            ctx,
            LocalReaction(
                relevant=True,
                detail="collect the posters",
                spoken_reply="That might work.",
            ),
        )
    assert check_conversation(
        ctx,
        LocalReaction(
            relevant=True,
            detail="collect the posters",
            spoken_reply="Collecting the posters would save the courier trip.",
        ),
    ) == (
        # Round 4: round 1 holds the terms for any kind — the offer is on
        # the table on screen, never quoted in the reply.
        "Collecting the posters would save the courier trip."
    )


def test_local_coach_cannot_read_an_unspoken_target(monkeypatch):
    from app.feedback_agent import build_prompt
    from app.schemas import FeedbackRequest

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    body = FeedbackRequest(
        counterpart="Parent",
        kind_label="Tutoring",
        difficulty="EASY",
        outcome="DEAL",
        items=[
            dict(
                name="Rate",
                direction="MORE",
                now_text="80",
                floor_text="90",
                agreed_text="100",
                target_text="140",
                verdict="LEFT_ON_TABLE",
            )
        ],
        rounds=[dict(number=1, user_message="I can include a worksheet.")],
    )
    prompt = build_prompt(body)
    assert "140" not in prompt
    assert all(s in prompt for s in ("worksheet", "90", "100"))


def test_local_partial_offer_rejects_an_unqualified_approval():
    from pydantic_ai import ModelRetry

    from app.reply_agent import LocalReaction, check_conversation
    from app.schemas import ReplyRequest

    body = ReplyRequest(
        counterpart="Manager",
        kind_label="Job terms",
        difficulty="EASY",
        round_number=2,
        final=False,
        offers_text="Days off 0.5 days",
        reaction="MOVED",
        user_message="Maya can cover my Friday shift.",
    )
    answer = LocalReaction(
        relevant=True,
        detail="Friday shift",
        spoken_reply="I can accommodate your Friday request.",
    )
    with pytest.raises(ModelRetry, match="approval"):
        check_conversation(SimpleNamespace(deps=body), answer)


def test_local_coach_retries_when_offer_is_attributed_to_player(monkeypatch):
    from pydantic_ai import ModelRetry

    from app.feedback_agent import check_feedback
    from app.schemas import FeedbackRequest

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    body = FeedbackRequest(
        counterpart="Manager",
        kind_label="Job terms",
        difficulty="EASY",
        outcome="DEAL",
        items=[
            dict(
                name="Days off",
                direction="MORE",
                now_text="0 days",
                floor_text="0.5 days",
                target_text="1 day",
                agreed_text="0.5 days",
                verdict="LEFT_ON_TABLE",
            )
        ],
        rounds=[dict(number=1, user_message="I need Friday off.")],
    )
    output = FeedbackOutput(
        rounds=[dict(number=1, tactic="OTHER", note="I need Friday off.")],
        strengths=["You specifically requested 0.5 days off."],
        next_try="Ask how to arrange coverage.",
    )
    with pytest.raises(ModelRetry, match="strengths and missed"):
        check_feedback(SimpleNamespace(deps=body), output)


def _manager_body(**changes):
    from app.schemas import ReplyRequest

    fields = dict(
        counterpart="Manager",
        kind_label="Job terms",
        difficulty="EASY",
        round_number=2,
        final=False,
        offers_text="Days off 0.5 days",
        reaction="MOVED",
        user_message=(
            "Maya offered to cover my Friday shift if I cover her Sunday shift."
        ),
        history=[
            dict(
                user="My sister's wedding is on Friday.",
                counterpart="Which shift would need cover? I can offer 0 days off.",
            )
        ],
    )
    return ReplyRequest(**(fields | changes))


@pytest.mark.parametrize(
    "spoken",
    [
        "That arrangement keeps Friday covered, fulfilling your request.",
        "This arrangement covers Sunday while granting you Friday off.",
        "Then you can have the day you asked for.",
    ],
)
def test_local_reaction_never_grants_a_partial_offer_in_words(spoken):
    from pydantic_ai import ModelRetry

    from app.reply_agent import LocalReaction, check_conversation

    answer = LocalReaction(detail="swap", spoken_reply=spoken)
    with pytest.raises(ModelRetry, match="approval"):
        check_conversation(SimpleNamespace(deps=_manager_body()), answer)


def test_local_moved_reaction_does_not_retell_who_covers_what():
    from pydantic_ai import ModelRetry

    from app.reply_agent import LocalReaction, check_conversation, third_parties

    assert third_parties(_manager_body().user_message) == {"Maya"}
    assert third_parties("My sister's wedding is on Friday. Could I go?") == set()
    ctx = SimpleNamespace(deps=_manager_body())
    with pytest.raises(ModelRetry, match="who does each task"):
        check_conversation(
            ctx,
            LocalReaction(
                detail="swap",
                spoken_reply="That shifts the Sunday coverage to Maya.",
            ),
        )
    assert check_conversation(
        ctx,
        LocalReaction(
            detail="swap", spoken_reply="That keeps the Friday shift fully staffed."
        ),
    ) == ("That keeps the Friday shift fully staffed. I can offer 0.5 days off.")


def test_local_reaction_may_not_repeat_an_earlier_reply():
    from pydantic_ai import ModelRetry

    from app.reply_agent import LocalReaction, check_conversation

    body = _manager_body(reaction="HELD", offers_text="Days off 0 days")
    with pytest.raises(ModelRetry, match="earlier round"):
        check_conversation(
            SimpleNamespace(deps=body),
            LocalReaction(
                detail="Friday", spoken_reply="Which shift would need cover?"
            ),
        )


def _finish(coroutine):
    """Run a coroutine that never suspends, without an event loop."""
    try:
        coroutine.send(None)
    except StopIteration as stop:
        return stop.value
    raise AssertionError("the coroutine suspended")


def _run(coroutine):
    """Run a coroutine that does suspend, on a fresh loop.

    Not asyncio.run: that replaces the thread's current event loop, which
    drops the reference to the loop the evals leave behind (pydantic_evals'
    evaluate_sync creates one via get_event_loop and never closes it) — the
    garbage collector then collects it mid-suite and pytest fails the test
    running at the time on the unclosed-loop warning. A loop driven
    directly leaves the thread's current loop alone, so the leftover loop
    is only collected at shutdown, as before.
    """
    import asyncio

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coroutine)
    finally:
        loop.close()


def test_local_topic_is_judged_apart_from_the_spoken_line(monkeypatch):
    from app import reply_agent
    from app.reply_agent import OFF_TOPIC, LocalReaction, check_conversation

    schema = LocalReaction.model_json_schema()
    assert list(schema["properties"]) == ["detail", "spoken_reply"]
    assert list(reply_agent.Topic.model_json_schema()["properties"]) == [
        "label",
        "detail",
    ]
    validators = [v.function for v in reply_agent.conversation_agent._output_validators]
    assert validators == [reply_agent.judge_topic, check_conversation]

    body = _manager_body(
        reaction="HELD",
        offers_text="Days off 0 days",
        user_message="Please, I really want Friday off.",
    )
    answer = LocalReaction(detail="Friday", spoken_reply="What would cover Friday?")
    ctx = SimpleNamespace(deps=body)
    for verdict in (False, True):

        async def judged(_body, verdict=verdict):
            return verdict

        monkeypatch.setattr(reply_agent, "is_off_topic", judged)
        output = _finish(reply_agent.judge_topic(ctx, answer))
        assert output.off_topic is verdict
        assert (check_conversation(ctx, output) == OFF_TOPIC) is verdict


def test_judge_topic_awaits_the_shared_task_instead_of_classifying_again(
    monkeypatch,
):
    """The topic run started with the conversation generation is awaited,
    not repeated: is_off_topic is never called when a task is set."""
    import asyncio

    from app import reply_agent
    from app.reply_agent import LocalReaction

    async def main():
        body = _manager_body(
            reaction="HELD",
            offers_text="Days off 0 days",
            user_message="Please, I really want Friday off.",
        )
        answer = LocalReaction(detail="Friday", spoken_reply="What would cover Friday?")
        ctx = SimpleNamespace(deps=body)

        async def never_called(_body):  # pragma: no cover - must not run
            raise AssertionError("is_off_topic was called despite the shared task")

        monkeypatch.setattr(reply_agent, "is_off_topic", never_called)
        for verdict in (True, False):
            task = asyncio.create_task(asyncio.sleep(0, result=verdict))
            reply_agent._TOPIC_TASK.set(task)
            try:
                output = await reply_agent.judge_topic(ctx, answer)
            finally:
                reply_agent._TOPIC_TASK.set(None)
            assert output.off_topic is verdict
        return True

    assert _run(main())


def test_a_timed_out_topic_check_treats_the_message_as_on_topic(monkeypatch):
    """A classifier that never answers does not fail the round: the shared
    task times out and the message is treated as on-topic."""
    import asyncio

    from app import reply_agent
    from app.reply_agent import LocalReaction

    async def main():
        async def slow(_body):
            await asyncio.sleep(10)

        monkeypatch.setattr(reply_agent, "is_off_topic", slow)
        monkeypatch.setattr(reply_agent, "REPLY_TIMEOUT_SECONDS", 0.05)
        monkeypatch.setattr(reply_agent, "local_ollama", lambda: True)
        body = _manager_body(user_message="Please, I really want Friday off.")
        task = reply_agent.start_topic_check(body)
        assert task is not None
        assert await task is False  # timed out, not off-topic
        answer = LocalReaction(detail="Friday", spoken_reply="What would cover Friday?")
        output = await reply_agent.judge_topic(SimpleNamespace(deps=body), answer)
        assert output.off_topic is False
        await reply_agent.discard_topic_check()
        return True

    assert _run(main())


def test_discard_topic_check_cancels_a_pending_task(monkeypatch):
    """The endpoint's finally: a still-running classification is cancelled
    and collected, so no task is left behind after the request."""
    import asyncio

    from app import reply_agent

    async def main():
        async def slow(_body):
            await asyncio.sleep(10)

        monkeypatch.setattr(reply_agent, "is_off_topic", slow)
        monkeypatch.setattr(reply_agent, "local_ollama", lambda: True)
        body = _manager_body(user_message="Please, I really want Friday off.")
        task = reply_agent.start_topic_check(body)
        assert task is not None and not task.done()
        await reply_agent.discard_topic_check()
        assert task.done() and task.cancelled()
        assert reply_agent._TOPIC_TASK.get() is None
        return True

    assert _run(main())


@pytest.mark.parametrize("text", ["That is fine.” ", 'Say "yes"', "Line\nbreak"])
def test_local_spoken_strings_cannot_hold_a_closing_quote(text):
    from pydantic import ValidationError

    from app.reply_agent import LocalReaction

    with pytest.raises(ValidationError):
        LocalReaction(detail="Friday", spoken_reply=text)
    assert LocalReaction(detail="Friday", spoken_reply="You’d like Friday off.")


def _feedback_request(**changes):
    from app.schemas import FeedbackRequest

    fields = dict(
        counterpart="Parent",
        kind_label="Freelance",
        difficulty="EASY",
        outcome="DEAL",
        items=[
            dict(
                name="Hourly tutoring rate",
                direction="MORE",
                now_text="80",
                floor_text="90",
                target_text="140",
                agreed_text="120",
                verdict="LEFT_ON_TABLE",
            )
        ],
        rounds=[
            dict(
                number=1,
                user_message="Maya can share the worksheets. I can add a report.",
            )
        ],
    )
    return FeedbackRequest(**(fields | changes))


def test_local_feedback_schema_keeps_list_sizes_and_asks_for_advice():
    import re

    from app.feedback_agent import advice_pattern

    output = OutputObjectDefinition(json_schema=FeedbackOutput.model_json_schema())
    request = ModelRequestContext(
        model=None,
        messages=[],
        model_settings=None,
        model_request_parameters=ModelRequestParameters(output_object=output),
    )
    ctx = SimpleNamespace(deps=_feedback_request())
    schema = constrain_round_count(ctx, request).model_request_parameters
    props = schema.output_object.json_schema["properties"]
    assert props["strengths"]["maxItems"] == props["missed"]["maxItems"] == 3
    assert props["missed"]["items"]["pattern"] == advice_pattern(200)
    assert props["next_try"]["pattern"] == advice_pattern(300)
    entry = props["rounds"]["prefixItems"][0]
    assert list(entry["properties"]) == ["number", "note", "tactic"]
    assert (
        "ALTERNATIVE: only another offer"
        in entry["properties"]["tactic"]["description"]
    )
    pattern = re.compile(advice_pattern(300))
    assert pattern.match("Ask the parent what would make a higher rate fair.")
    assert not pattern.match("You didn't state why the day matters.")
    assert not pattern.match('Ask "why"')


def test_local_coach_prompt_names_whose_value_each_is(monkeypatch):
    from app.feedback_agent import build_prompt

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    prompt = build_prompt(_feedback_request())
    data = json.loads(prompt.splitlines()[-1])
    item = data["items"][0]
    assert item["player_private_floor_never_said"] == "90"
    assert item["counterpart_offer_the_player_accepted"] == "120"
    assert item["player_wants"] == "a higher value"
    assert "140" not in prompt and "arguments" not in data
    assert "'their daughter'" in prompt and "Never advise revealing" in prompt


@pytest.mark.parametrize(
    ("field", "line"),
    [
        ("missed", "Acknowledge the parent's floor of 90 before asking."),
        ("next_try", "Mention their rate of one hundred and twenty dollars."),
    ],
)
def test_local_coach_retry_quotes_the_line_with_a_figure(monkeypatch, field, line):
    from pydantic_ai import ModelRetry

    from app.feedback_agent import check_feedback

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    request = _feedback_request()
    fields = dict(
        rounds=[dict(number=1, tactic="TRADE", note="Maya can share the worksheets.")],
        strengths=["You offered a report."],
        missed=["Ask what the reports should cover."],
        next_try="Ask what a fair rate would be.",
    )
    fields[field] = [line] if field == "missed" else line
    with pytest.raises(ModelRetry, match=re.escape(f"“{line}”")):
        check_feedback(SimpleNamespace(deps=request), FeedbackOutput(**fields))


def test_local_next_try_is_for_the_counterpart_not_a_colleague(monkeypatch):
    from pydantic_ai import ModelRetry

    from app.feedback_agent import check_feedback

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    request = _feedback_request()
    output = FeedbackOutput(
        rounds=[dict(number=1, tactic="TRADE", note="I can add a report.")],
        strengths=["You offered a report."],
        next_try="Ask Maya whether she can share more worksheets.",
    )
    with pytest.raises(ModelRetry, match="next talk with Parent"):
        check_feedback(SimpleNamespace(deps=request), output)
    output.next_try = "Ask the parent what the reports should cover."
    result = check_feedback(SimpleNamespace(deps=request), output)
    assert result.rounds[0].note == "You offered an exchange: “I can add a report.”"


def test_local_coach_writes_to_the_player_as_you(monkeypatch):
    from pydantic_ai import ModelRetry

    from app.feedback_agent import check_feedback

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    output = FeedbackOutput(
        rounds=[dict(number=1, tactic="TRADE", note="I can add a report.")],
        strengths=["They offered a report."],
        next_try="Ask the parent what the reports should cover.",
    )
    with pytest.raises(ModelRetry, match="as 'you'"):
        check_feedback(SimpleNamespace(deps=_feedback_request()), output)


@pytest.mark.parametrize(
    "message,is_opener",
    [
        (
            "Could we discuss my hourly rate for tutoring your daughter in algebra?",
            True,
        ),
        ("Can we talk about the delivery fee?", True),
        ("Could we discuss my rate given the extra preparation?", False),
        ("Can we discuss delivery? I can collect the boxes myself.", False),
    ],
)
def test_local_coach_distinguishes_opening_a_topic_from_support(message, is_opener):
    from app.feedback_agent import discussion_opener

    assert discussion_opener(message) is is_opener


def test_local_coach_does_not_credit_the_counterpart_with_the_player_trade(monkeypatch):
    from pydantic_ai import ModelRetry

    from app.feedback_agent import check_feedback

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    request = _feedback_request()
    output = FeedbackOutput(
        rounds=[dict(number=1, tactic="TRADE", note="I can add a report.")],
        strengths=["You offered a report."],
        next_try="Ask what their reasoning is for offering the report.",
    )
    with pytest.raises(ModelRetry, match="origin"):
        check_feedback(SimpleNamespace(deps=request), output)
    output.next_try = "Ask what they would want to learn from your report."
    assert (
        check_feedback(SimpleNamespace(deps=request), output).next_try
        == output.next_try
    )


def test_local_coach_keeps_third_party_shift_with_its_owner(monkeypatch):
    from pydantic_ai import ModelRetry

    from app.feedback_agent import check_feedback

    monkeypatch.setattr("app.feedback_agent.local_ollama", lambda: True)
    trade = "Maya will cover Friday if I cover her Sunday shift."
    request = _feedback_request(rounds=[dict(number=1, user_message=trade)])
    output = FeedbackOutput(
        rounds=[dict(number=1, tactic="TRADE", note=trade)],
        strengths=["You proposed an exchange."],
        missed=["Confirm with the manager that you will cover your Sunday shift."],
        next_try="Ask whether the arrangement works for the team.",
    )
    with pytest.raises(ModelRetry, match="someone else's Sunday shift"):
        check_feedback(SimpleNamespace(deps=request), output)
    output.missed = ["Confirm with the manager that Maya can cover Friday."]
    assert check_feedback(SimpleNamespace(deps=request), output).missed == output.missed
