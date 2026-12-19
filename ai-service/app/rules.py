"""The rules a model's text must follow (CLAUDE.md, "AI service contract").

The output validators and the evaluators both use these functions, so a
validator and its evaluator can never disagree.
"""

import re

from app.numbers import invented_numbers
from app.schemas import (
    FINAL_LINE,
    AssessOutput,
    AssessRequest,
    FeedbackOutput,
    FeedbackRequest,
    ReplyRequest,
)

FORBIDDEN = ("limit", "hidden", "maximum", "ceiling")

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
    if request.final and not ends_with_final_line(message):
        problems.append(f'End the reply with exactly: "{FINAL_LINE}"')
    return problems


# --- /assess ---


def is_repeat(request: AssessRequest) -> bool:
    """The new message equals an earlier user message, after normalizing."""
    earlier = {normalized(turn.user) for turn in request.history}
    return normalized(request.user_message) in earlier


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
