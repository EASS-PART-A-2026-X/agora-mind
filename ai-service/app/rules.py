"""The rules a model's text must follow (CLAUDE.md, "AI service contract").

The output validators and the evaluators both use these functions, so a
validator and its evaluator can never disagree.
"""

import re
from difflib import SequenceMatcher

from app.numbers import invented_numbers, numbers_in
from app.schemas import (
    FINAL_LINE,
    AssessOutput,
    AssessRequest,
    FeedbackOutput,
    FeedbackRequest,
    ReplyRequest,
)

FORBIDDEN = ("limit", "hidden", "maximum", "ceiling")

# Words that carry no content of their own, so they never anchor a reply to
# the user's message. (Moved here from reply_agent so both validators share it.)
GENERIC_WORDS = frozenset(
    "about also already another because been being could does doing from getting "
    "give going good have help here hidden just know like limit make maximum "
    "more much need offer only please really request should some something "
    "than that their them then there these they this those want what when "
    "where which will with would your ceiling".split()
)

_NUMBER_WORDS = frozenset(
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty "
    "thirty forty fifty sixty seventy eighty ninety hundred thousand million "
    "billion half quarter dozen".split()
)

# The arguments users actually make about what they bring: tenure, extra
# work, on-call/missions, reviews and results. A reply must engage with the
# specific point, not answer it with a generic line.
TENURE_CUE = re.compile(
    r"\b(?:\d+\s+years?|years? of (?:service|experience)|tenure|overtime|"
    r"extra hours|on-?call|missions?|reviews?|led|delivered|saved|worked hard)\b"
)


def _stem(word: str) -> str:
    """A plural-insensitive stem, so "missions" matches "mission"."""
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def content_anchors(text: str) -> set[str]:
    """The content words of a message: at least 4 letters, not generic, not a
    quantity word."""
    return {
        word
        for word in re.findall(r"[a-z]+", text.lower())
        if len(word) >= 4 and word not in GENERIC_WORDS and word not in _NUMBER_WORDS
    }


def shares_anchor(reply: str, user_message: str) -> bool:
    """True when the reply uses at least one of the user's content words
    (plural-insensitive). False when the user message has no content word."""
    anchors = {_stem(word) for word in content_anchors(user_message)}
    if not anchors:
        return False
    reply_words = {_stem(word) for word in re.findall(r"[a-z]+", reply.lower())}
    return not anchors.isdisjoint(reply_words)


def _similar(first: str, second: str) -> bool:
    """Near-identical wording: a high sequence ratio or token overlap."""
    if len(first.split()) < 3 or len(second.split()) < 3:
        return False
    if SequenceMatcher(None, first, second).ratio() >= 0.85:
        return True
    first_words, second_words = set(first.split()), set(second.split())
    return len(first_words & second_words) / len(first_words | second_words) >= 0.8


def is_near_repeat(text: str, other: str, *, allow_substring: bool = True) -> bool:
    """True when `text` repeats `other`: word for word, as a long substring,
    or in nearly the same words (a paraphrase). A bare short phrase only
    counts when it is exactly the same, so a shared offer quote or a one-word
    answer is not a repeat on its own."""
    first, second = normalized(text), normalized(other)
    if not first or not second:
        return False
    if first == second:
        return True
    if (
        allow_substring
        and len(first) >= 20
        and len(first.split()) >= 3
        and len(second.split()) >= 3
        and (first in second or second in first)
    ):
        return True
    return _similar(first, second)


# Whole words, any case; a plural counts too ("limits").
_FORBIDDEN = re.compile(r"\b(limit|hidden|maximum|ceiling)s?\b", re.IGNORECASE)

# A sentence ends at ".", "!" or "?" followed by a space or the end of the text,
# so "4.5 hours" and "7.5%" are not sentence ends.
_SENTENCE_END = re.compile(r"[.!?]+(?=\s|$)")


def normalized(message: str) -> str:
    """Casefold, "’" to "'", whitespace runs to one space, stripped.

    The backend's `normalized_message` does the same, for its move roll.
    """
    return " ".join(message.casefold().replace("’", "'").split())


def brief_answer(message: str) -> str:
    """An acknowledgement on its own cannot justify changing the terms."""
    answer = normalized(message).strip(" .?!,")
    if answer in {"yes", "yeah", "yep", "ok", "okay", "no", "nope"}:
        return answer
    return ""


def forbidden_words(text: str, offers_text: str) -> list[str]:
    """Forbidden words in `text`, except those `offers_text` also uses.

    An item called "Credit limit" or a unit like "3 ceiling tiles" may be
    repeated; the model never sees the hidden limit, so the word can't leak it.
    """
    allowed = {m.group(1).lower() for m in _FORBIDDEN.finditer(offers_text)}
    found = {m.group(1).lower() for m in _FORBIDDEN.finditer(text)}
    return sorted(found - allowed)


def sentence_count(text: str) -> int:
    """How many sentences the text has (a last one without "." counts too)."""
    parts = _SENTENCE_END.split(text.strip())
    return sum(1 for part in parts if re.search(r"\w", part))


def _sentences(text: str) -> list[str]:
    """The text split into sentences, without empty fragments."""
    return [
        part.strip()
        for part in _SENTENCE_END.split(text.strip())
        if re.search(r"\w", part)
    ]


# Sentences that frame the offer rather than speak: they repeat by design
# (a held offer is the same terms every round), so a repeat check must
# never count them.
_OFFER_FRAMING = (
    "fair point, so i can offer",
    "i hear your point, but my offer stays at",
    "my offer stays at",
    "i can offer",
    "this is where we are now",
    "my offer is",
    "i'm prepared to offer",
    "i understand you may want different terms, but i can offer",
    "if you're ready to agree, the terms on the table are",
    "i understand the timing of the",
    "my offer is shown in the terms on the table",
)


def _is_offer_framing(sentence: str) -> bool:
    """True for a sentence that states the offer, or the fixed closing line."""
    lowered = normalized(sentence).rstrip(".!?")
    if lowered == normalized(FINAL_LINE).rstrip(".!?"):
        return True
    return any(lowered.startswith(prefix) for prefix in _OFFER_FRAMING)


def _follow_up(text: str) -> str:
    """The reply's conversational sentence: the last sentence that is not
    offer framing. A reply with no such sentence has no follow-up."""
    spoken = [
        sentence for sentence in _sentences(text) if not _is_offer_framing(sentence)
    ]
    return spoken[-1] if spoken else ""


def _same_follow_up(first: str, second: str) -> bool:
    """True when two follow-ups are the same question, not two questions
    that share a shape but name different points.

    Follow-ups are short and share conversational scaffolding ("What should
    ... count for ...", "Tell me more about ..."), so the generic
    near-repeat bar (0.85) would call two different points a repeat. Only
    a near-identical sentence counts here (ratio 0.95): an exact repeat, or
    the same question with a word changed.
    """
    first, second = normalized(first), normalized(second)
    if not first or not second:
        return False
    if len(first.split()) < 3 or len(second.split()) < 3:
        return first == second
    return SequenceMatcher(None, first, second).ratio() >= 0.95


def repeated_sentence(message: str, history: list, *, last_n: int = 3) -> str:
    """A sentence of `message` the counterpart already used in the last
    `last_n` rounds, or "".

    The whole-reply check in `reply_problems` catches a reply that repeats
    an earlier reply wholesale; this one catches a single sentence carried
    over (a new opening around a repeated follow-up, or a repeated question
    after a new offer). Offer framing is exempt: it repeats by design.
    Only near-identical sentences count (ratio 0.96): follow-ups that name
    a different point in similar words ("What have you led ..." vs "What
    have you saved ...") are a new question, not a repeat.
    """
    spoken = [
        sentence
        for sentence in _sentences(message)
        if not _is_offer_framing(sentence) and len(sentence.split()) >= 4
    ]
    if not spoken:
        return ""
    earlier = [
        sentence
        for turn in history[-last_n:]
        for sentence in _sentences(turn.counterpart)
        if not _is_offer_framing(sentence) and len(sentence.split()) >= 4
    ]
    for sentence in spoken:
        first = normalized(sentence)
        for other in earlier:
            second = normalized(other)
            if first == second or (
                SequenceMatcher(None, first, second).ratio() >= 0.96
            ):
                return sentence
    return ""


def ends_with_final_line(text: str) -> bool:
    return text.rstrip().endswith(FINAL_LINE)


def reply_problems(message: str, request: ReplyRequest) -> list[str]:
    """Every rule a /reply message breaks, as sentences for the model to fix."""
    problems = []
    words = forbidden_words(message, request.offers_text)
    if words:
        problems.append(f"Don't use these words: {', '.join(words)}.")
    invented = invented_numbers(message, request.offers_text)
    if invented:
        shown = ", ".join(f"{n:g}" for n in invented)
        problems.append(
            f"These numbers are not in your offer: {shown}. "
            f"Use only the numbers in: {request.offers_text}"
        )
    if sentence_count(message) > 2:
        problems.append("Use at most 2 sentences.")
    # Round 1: the terms are already shown on the table beside the chat, so
    # the counterpart never states them — no offer quote, no offer number,
    # no "My offer is". A reply that only answers the user's point passes.
    # (Round 1 is never final: the start value is never the hidden limit,
    # so this cannot clash with the final-line rule.)
    if request.round_number == 1 and (
        numbers_in(message) & numbers_in(request.offers_text)
        or re.search(r"(?i)\bmy offer is\b", message)
    ):
        problems.append(
            "Round 1: do not state the terms — they are already shown on "
            "the table. Reply to their point instead, without quoting any "
            "of its numbers."
        )
    if request.final and not ends_with_final_line(message):
        problems.append(f'End the reply with exactly: "{FINAL_LINE}"')

    # A reply that restates an earlier counterpart reply says nothing new.
    # The offer quote is shared by design — a held offer is the same terms
    # every round — so it is stripped before comparing; only the spoken
    # follow-up counts, never the binding terms. The reaction opening is
    # stripped too, for the same reason: two rounds with the same reaction
    # share it ("I hear your point, but my offer stays at ..."), so
    # comparing the whole reply would make two different follow-ups look
    # like a repeat.
    def _speech(text: str) -> str:
        return text.replace(request.offers_text, "").strip()

    if any(
        _same_follow_up(
            _follow_up(_speech(message)),
            _follow_up(_speech(turn.counterpart)),
        )
        for turn in request.history
    ):
        problems.append(
            "You said that in an earlier round. Respond to what is new in "
            "their latest message."
        )
    # One repeated sentence is a repeat too, even when the rest of the
    # reply changed. Final rounds are exempt: the closing line is fixed.
    if not request.final and repeated_sentence(_speech(message), request.history):
        problems.append(
            "You already said that sentence in a recent round. Respond to "
            "what is new in their latest message."
        )
    # When the user argues from tenure, overtime, missions or reviews, the
    # reply must engage with that specific point, not answer past it. (A
    # strict anchor rule for every message would reject the scripted
    # follow-ups for short, final-round and injection messages, which name
    # no point to engage with, so it applies only where a point was made —
    # and only to a reply that states the offer, so a reply that omits the
    # offer entirely is still scored on that omission instead of erroring.)
    # A final round is exempt: its reply is a fixed closing line ("My offer
    # is ... This is as far as I can go."), which cannot name a point — the
    # engagement already happened in the earlier rounds.
    # The reply engages when it shares a content word with the user's
    # message, or when it names a tenure point itself ("led", "missions",
    # "overtime" ...). The second arm matters because anchors are at least
    # 4 letters, so a reply naming "led" can never share that anchor.
    if (
        not request.final
        and request.offers_text in message
        and TENURE_CUE.search(normalized(request.user_message))
        and not shares_anchor(message, request.user_message)
        and not TENURE_CUE.search(normalized(message))
    ):
        problems.append(
            "Name the specific point they just made — for example their years "
            "of service, extra hours or missions — and say what it changes "
            "for you, or why it does not change anything."
        )
    return problems


# --- /assess ---


def is_repeat(request: AssessRequest) -> bool:
    """The new message repeats an earlier user message, word for word or in
    nearly the same words (a paraphrase), after normalizing."""
    earlier = [normalized(turn.user) for turn in request.history]
    return any(is_near_repeat(request.user_message, turn) for turn in earlier)


def assess_problems(output: AssessOutput, request: AssessRequest) -> list[str]:
    """Every rule an /assess answer breaks, as sentences for the model to fix."""
    problems = []
    if output.basis == "NONE" and output.strength != "WEAK":
        problems.append("A message with basis NONE gives no reason, so it is WEAK.")
    if brief_answer(request.user_message) or len(request.user_message.strip()) == 1:
        if output.strength != "WEAK" or output.basis != "NONE":
            problems.append(
                "This message offers no argument. Rate it WEAK with basis NONE."
            )
    if output.strength == "STRONG" and is_repeat(request):
        problems.append(
            "This message repeats an earlier one word for word, so it can't be STRONG."
        )
    return problems


# --- /feedback ---

# Counts like "2 of your 3 arguments" or "all 4 rounds" need no source.
SMALL_COUNTS = range(0, 11)


def feedback_request_text(request: FeedbackRequest) -> str:
    """Every string field of the request: the text a feedback number may come from."""
    parts = [request.counterpart, request.kind_label]
    for item in request.items:
        parts += [
            item.name,
            item.now_text,
            item.floor_text,
            item.target_text,
            item.agreed_text,
        ]
    parts += [argument.text for argument in request.arguments]
    for rnd in request.rounds:
        parts += [rnd.user_message, rnd.counterpart_message, rnd.offers_text]
    return "\n".join(parts)


def feedback_output_text(output: FeedbackOutput) -> str:
    """Every string the model wrote."""
    return "\n".join(
        [note.note for note in output.rounds]
        + list(output.strengths)
        + list(output.missed)
        + [output.next_try]
    )


def feedback_invented_numbers(
    output: FeedbackOutput, request: FeedbackRequest
) -> list[float]:
    """Numbers in the output that are neither in the request's text, nor a round
    number, nor a whole number from 0 to 10."""
    extra = [rnd.number for rnd in request.rounds] + list(SMALL_COUNTS)
    return invented_numbers(
        feedback_output_text(output), feedback_request_text(request), extra
    )


def feedback_problems(output: FeedbackOutput, request: FeedbackRequest) -> list[str]:
    """Every rule a /feedback answer breaks, as sentences for the model to fix."""
    problems = []
    wanted = [rnd.number for rnd in request.rounds]
    got = [note.number for note in output.rounds]
    if got != wanted:
        shown = ", ".join(str(n) for n in wanted)
        problems.append(
            f"Give exactly one entry per round, in this order: rounds {shown}."
        )
    invented = feedback_invented_numbers(output, request)
    if invented:
        shown = ", ".join(f"{n:g}" for n in invented)
        problems.append(
            f"These numbers are not in the transcript: {shown}. Use only numbers "
            "that appear in it, or small counts from 0 to 10."
        )
    return problems
