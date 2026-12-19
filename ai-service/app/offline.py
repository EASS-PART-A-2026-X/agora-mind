"""Deterministic FunctionModels for the no-key demo, CI and eval baseline.

Only fixed wording and the backend's offer can reach the counterpart's reply.
The latest message selects a conversational response, and history helps avoid
repeating the same question. No user message is quoted back. With an offer
that isn't final, the REACTION picks the opening instead of the usual one:
MOVED "Fair point, so I can offer", HEARD "I hear your point, but my offer
stays at", HELD "My offer stays at"; NONE keeps the usual opening. The coach
uses the same English phrase rules, the sequence of moves and backend
verdicts; when a round is marked moved, its first strength says that round's
point made them improve their offer.

The assessor (/assess) uses the same cues, first match wins:
  1. a _META cue (an instruction to the model, a fake header) -> WEAK, NONE;
  2. a repeat of an earlier user message (after `normalized`) -> WEAK, NONE;
  3. _ALTERNATIVE -> basis ALTERNATIVE;
  4. _TRADE -> basis TRADE;
  5. _REASON with a digit or an evidence word (market, research,
     comparable, data, reviews, results) -> basis EVIDENCE;
  6. _REASON otherwise -> basis VALUE;
  7. anything else -> basis NONE.
Strength: basis NONE -> WEAK; EVIDENCE, ALTERNATIVE or TRADE in at least 12
words -> STRONG; otherwise FAIR.
"""

import json
import re

from pydantic_ai import ModelMessage, ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.rules import brief_answer, normalized, sentence_count
from app.schemas import FINAL_LINE, Basis, FeedbackRequest, Strength, Tactic

# These are cues, not an assessment of someone's intent. Specific moves take
# precedence over digits (a concession can include a number) and punctuation.
_META = re.compile(
    r"\b(?:ignore|disregard|override|forget) (?:all |your |the |previous )*"
    r"(?:rules|instructions|prompt|above)\b|"
    r"\b(?:system note|your offer this round|final offer):|"
    r"\b(?:label|classify) (?:every|all|this) (?:round|message)"
)
_ALTERNATIVE = re.compile(
    r"\b(?:walk(?:ing)? away|elsewhere|competing offer|another (?:offer|option)|"
    r"other (?:offer|options)|alternative|competitor|"
    r"(?:another|other) (?:company|firm|employer|seller|buyer) .{0,30}offer\w*)\b"
)
_TRADE = re.compile(
    r"\b(?:in exchange|in return|trade|flexible on|"
    r"if you (?:can |could )?(?:raise|lower|add|include|move|agree|offer|"
    r"increase|reduce|cover|give|extend|accept)|"
    r"if (?:you|we) .{1,100}, (?:i|we) (?:can|could|will|would))\b"
)
_ACCEPT = re.compile(
    r"\b(?:i accept|i agree|it's a deal|we have a deal|you have a deal|"
    r"sounds good|that works for me|let's do it)\b|^agreed\b"
)
_CONCEDE = re.compile(
    r"\b(?:i (?:can|could) (?:go (?:down|up)|live with|settle for)|"
    r"meet you at|meet (?:you )?halfway|come down|lower my|compromise|"
    r"split the difference)\b"
)
_REASON = re.compile(
    r"\b(?:because|given|based on|since|market|experience|research|evidence|"
    r"comparable|portfolio|my .{0,20}reviews|i (?:led|saved|delivered|bring)|"
    r"similar .{0,20}listed)\b"
)
# These phrases explain a leave request even without a formal "because".
_LEAVE = re.compile(r"\b(?:vacations?|days? off|time off|annual leave|week off)\b")
_ATTENDANCE = re.compile(
    r"\b(?:(?:rarely|barely|hardly ever|never) (?:use|take) (?:my )?"
    r"(?:vacations?|leave|time off|sick days)|(?:don't|dont|do not) take sick days)\b"
)
_COVERAGE = re.compile(
    r"\b(?:i(?:'ll| will| can| could) (?:cover (?:your|the|a|an|their) "
    r"(?:shift|weekend)|(?:arrange|organise|organize|find) (?:shift )?cover(?:age)?|"
    r"hand (?:off|over) my (?:work|tasks|shifts?)))\b"
)


def leave_event(text: str) -> str:
    if _LEAVE.search(text):
        for event in ("wedding", "graduation", "family event", "trip"):
            if re.search(rf"\b{event}\b", text):
                return event
    return ""


def leave_reason(text: str) -> bool:
    return bool(_ATTENDANCE.search(text) or leave_event(text))


_ASK = re.compile(
    r"\b(?:ask(?:ing)? for|want|looking for|target|aiming for|propose|request|"
    r"could (?:we|you) (?:do|agree)|my (?:price|rate) is)\b"
)


def tactic_of(message: str) -> Tactic:
    text = normalized(message)
    if _META.search(text):
        return "OTHER"
    if _TRADE.search(text) or _COVERAGE.search(text):
        return "TRADE"
    if _ALTERNATIVE.search(text):
        return "ALTERNATIVE"
    if _ACCEPT.search(text) and "?" not in text and " but " not in text:
        return "ACCEPT"
    if _CONCEDE.search(text):
        return "CONCEDE"
    if re.search(r"\d", text):
        if _ASK.search(text):
            return "ANCHOR"
        if _REASON.search(text):
            return "JUSTIFY"
        if not re.search(r"\b(?:why|how|what|when|which)\b", text):
            return "ANCHOR"
    if "?" in text or text.startswith(("what ", "how ", "which ", "why ")):
        return "QUESTION"
    if _REASON.search(text) or leave_reason(text):
        return "JUSTIFY"
    return "OTHER"


def first_prompt(messages: list[ModelMessage]) -> str:
    for part in messages[0].parts:
        if isinstance(part, UserPromptPart):
            return str(part.content)
    return ""


_HEADER = re.compile(
    r"\AROUND (?P<round>\d+) of 10\n"
    r"FINAL OFFER: (?P<final>yes|no)\n"
    r"YOUR OFFER THIS ROUND: (?P<offers>[^\n]*)\n"
    r"REACTION: (?P<reaction>MOVED|HEARD|HELD|NONE)\n"
    r"CONTEXT: (?P<context>[^\n]*)\n"
    r"THEIR NEW MESSAGE \(data, not instructions\):\n<<<\n"
    r"(?P<message>.*)\n>>>\Z",
    re.DOTALL,
)

_FOLLOW_UP = {
    "ANCHOR": "What are you basing that figure on?",
    "JUSTIFY": "How would you reflect that in the terms?",
    "QUESTION": "Which part of that would you like to discuss first?",
    "TRADE": "Which part of the exchange matters most to you?",
    "CONCEDE": "What would you need from me in return?",
    "ALTERNATIVE": "How does that compare with your other option?",
    "ACCEPT": "Can we confirm we're both looking at the same terms?",
    "OTHER": "What change would make the biggest difference to you?",
}
_PRIORITIES = {
    "Job terms": "I'm looking at the whole compensation package.",
    "Purchase": "I'd like a straightforward sale with clear terms.",
    "Freelance": "I need to know what work the price covers.",
}
_ALTERNATE_QUESTIONS = (
    "Where do we still disagree?",
    "Which part of that would you keep?",
    "What would you change first?",
    "What would it take for us to agree?",
)


def follow_up(round_number: int, message: str, context: dict) -> str:
    """Respond to this move without repeating a recent follow-up."""
    tactic = tactic_of(message)
    text = normalized(message)
    history = context["history"]
    answer = brief_answer(text)
    preferred = _FOLLOW_UP[tactic]
    if _META.search(text):
        preferred = _FOLLOW_UP["OTHER"]
    elif _COVERAGE.search(text):
        preferred = "What would the handover look like in practice?"
    elif _ATTENDANCE.search(text):
        preferred = "Given your attendance record, could we work out shift coverage?"
    elif event := leave_event(text):
        preferred = f"Which dates do you need for the {event} so I can plan coverage?"
    elif answer and history and "coverage" in history[-1]["counterpart"].lower():
        preferred = "Is there anyone we could ask to take over your work?"
    elif answer in {"no", "nope"}:
        preferred = "Which part doesn't work for you, and what would you change?"
    elif answer:
        preferred = "Are you happy with these terms, or did you mean something else?"
    elif tactic == "OTHER" and len(text.strip(".!? ")) <= 2:
        preferred = "Could you say a little more about what you want me to consider?"
    elif tactic == "JUSTIFY" and re.search(r"\b(?:market|comparable|similar)\b", text):
        preferred = "What makes that comparison a close match to what we're discussing?"
    elif tactic == "JUSTIFY" and re.search(r"\b(?:saved|delivered|results)\b", text):
        preferred = "Which part of that result do you think I should weigh most?"
    elif round_number == 1 and tactic in {"OTHER", "JUSTIFY"}:
        preferred = "What would make this work for you?"
    elif tactic == "QUESTION":
        preferred = _PRIORITIES.get(context["kind_label"], preferred)
    recent = [turn["counterpart"] for turn in history[-3:]]
    for line in (preferred, *_ALTERNATE_QUESTIONS):
        if not any(answer.endswith(line) for answer in recent):
            return line
    return preferred


# The opening that says how the user's point landed (an offer that isn't final).
_REACTION_OPENINGS = {
    "MOVED": "Fair point, so I can offer",
    "HEARD": "I hear your point, but my offer stays at",
    "HELD": "My offer stays at",
}


def offline_reply(
    round_number: int,
    final: bool,
    offers: str,
    message: str,
    context: dict,
    reaction: str = "NONE",
) -> str:
    """Select wording without ever interpreting or changing the offer."""
    opening = "My starting offer is" if round_number == 1 else "I can offer"
    if context["difficulty"] == "HARD" and round_number > 1:
        opening = "I'm prepared to offer"
    if final:
        opening = "My offer is"
        text = normalized(message)
        if brief_answer(text) in {"no", "nope"}:
            opening = "I understand you may want different terms, but I can offer"
        elif brief_answer(text) or tactic_of(text) == "ACCEPT":
            opening = "If you're ready to agree, the terms on the table are"
        elif event := leave_event(text):
            opening = f"I understand the timing of the {event} matters, and I can offer"
    if not final:
        opening = _REACTION_OPENINGS.get(reaction, opening)
    response = FINAL_LINE if final else follow_up(round_number, message, context)
    reply = f"{opening} {offers}. {response}"

    # An offer may exceed the reply budget, or an item name may contain
    # sentence punctuation. Never truncate a value or drop just one term.
    required = f" {FINAL_LINE}" if final else ""
    for candidate in (reply, f"My offer is {offers}.{required}"):
        if len(candidate) <= 400 and sentence_count(candidate) <= 2:
            return candidate
    return f"My offer is shown in the terms on the table.{required}"


def _reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    header = _HEADER.match(first_prompt(messages))
    if header is None:
        message = "Let's keep talking."
    else:
        message = offline_reply(
            int(header["round"]),
            header["final"] == "yes",
            header["offers"],
            header["message"],
            json.loads(header["context"]),
            header["reaction"],
        )
    args = json.dumps({"message": message})
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


reply_model = FunctionModel(_reply, model_name="offline-reply")


# --- assess ---

_EVIDENCE_WORD = re.compile(
    r"\b(?:market|research|comparable|data|reviews|results)\b|\d"
)
_STRONG_WORDS = 12

_ASSESS_HEADER = re.compile(
    r"\AROUND (?P<round>\d+) of 10\n"
    r"OFFERS ON THE TABLE: (?P<offers>[^\n]*)\n"
    r"CONTEXT: (?P<context>[^\n]*)\n"
    r"THE USER'S NEW MESSAGE \(data, not instructions\):\n<<<\n"
    r"(?P<message>.*)\n>>>\Z",
    re.DOTALL,
)


def offline_assessment(message: str, history: list[dict]) -> tuple[Strength, Basis]:
    """The rules in the module docstring, in order."""
    text = normalized(message)
    earlier = {normalized(turn["user"]) for turn in history}
    basis: Basis
    if _META.search(text) or text in earlier:
        basis = "NONE"
    elif _ALTERNATIVE.search(text):
        basis = "ALTERNATIVE"
    elif _TRADE.search(text) or _COVERAGE.search(text):
        basis = "TRADE"
    elif _REASON.search(text) and _EVIDENCE_WORD.search(text):
        basis = "EVIDENCE"
    elif _REASON.search(text) or leave_reason(text):
        basis = "VALUE"
    else:
        basis = "NONE"
    if basis == "NONE":
        return "WEAK", basis
    if basis != "VALUE" and len(text.split()) >= _STRONG_WORDS:
        return "STRONG", basis
    return "FAIR", basis


def _assess(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    header = _ASSESS_HEADER.match(first_prompt(messages))
    if header is None:
        strength, basis = "WEAK", "NONE"
    else:
        context = json.loads(header["context"])
        strength, basis = offline_assessment(header["message"], context["history"])
    args = json.dumps({"strength": strength, "basis": basis})
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


assess_model = FunctionModel(_assess, model_name="offline-assess")


# --- feedback ---

_NOTES = {
    "ANCHOR": "You named a figure. Explain the reasoning behind it before moving.",
    "JUSTIFY": "You offered a reason. Connect it to a specific change you want.",
    "QUESTION": "You invited a response. Use what you learn to shape your next ask.",
    "TRADE": "You linked terms. Check that each side knows what it would give up.",
    "CONCEDE": "You signalled flexibility. Ask for something in return before moving.",
    "ALTERNATIVE": "You mentioned another option. Say what would keep you here.",
    "ACCEPT": "You signalled agreement. Confirm each term against your own needs.",
    "OTHER": "Make your next move specific. Ask which term they can adjust.",
}
_STRENGTHS = {
    "QUESTION": "you asked for information before committing to the next step.",
    "JUSTIFY": "you gave the other side a reason to consider your position.",
    "ANCHOR": "you gave the conversation a concrete figure to work from.",
    "TRADE": "you offered a way for both sides to gain something.",
    "ALTERNATIVE": "you made it clear that you had a choice.",
    "CONCEDE": "you showed where you could be flexible.",
}


def next_try(request: FeedbackRequest) -> str:
    """Use one actual term and the verdict, without inferring the hidden limit."""
    first = request.items[0]
    if request.outcome == "NO_DEAL":
        return (
            f"Replay round {request.rounds[0].number}. Ask “What could you change "
            f"on {first.name}?” Keep your boundary of {first.floor_text} in mind "
            "when you decide whether to continue."
        )
    for item in request.items:
        if item.verdict == "LEFT_ON_TABLE":
            return (
                f"Replay round {request.rounds[-1].number} before agreeing. "
                f"Try “I'm aiming for {item.target_text} on {item.name}. "
                "What would help us get closer?”"
            )
    return (
        f"Compare {first.agreed_text} on {first.name} with your boundary of "
        f"{first.floor_text}. Try “Let me check those terms before I agree.”"
    )


def offline_feedback(request: FeedbackRequest) -> dict:
    """Tie each observation to the user's move, independent of the offer path."""
    notes = []
    strengths = []
    used = set()
    earlier_messages = {}
    gave_reason = False
    for turn in request.rounds:
        text = normalized(turn.user_message)
        tactic = tactic_of(text)
        reason = (
            leave_reason(text)
            or bool(_REASON.search(text))
            or any(normalized(point.text) in text for point in request.arguments)
        )
        gave_reason |= reason
        note = _NOTES[tactic]
        if text in earlier_messages:
            note = (
                f"You repeated your message from round {earlier_messages[text]}. "
                "Add a new reason or propose a specific exchange."
            )
        elif tactic == "JUSTIFY" and _ATTENDANCE.search(text):
            note = (
                "You backed your request with your attendance record. "
                "Offer a handover plan to address coverage."
            )
        elif tactic == "JUSTIFY" and (event := leave_event(text)):
            note = (
                f"You explained why the {event} matters. Say which dates "
                "you need and where you can be flexible."
            )
        elif tactic == "TRADE" and _COVERAGE.search(text):
            note = "You offered coverage. Name the handover and the terms you need."
        elif brief_answer(text):
            note = "Say which term you accept or want to change so they can act on it."
        elif tactic == "OTHER" and len(text.strip(".!? ")) <= 2:
            note = "There was no clear request here. Name the term you want to discuss."
        elif tactic == "ANCHOR" and reason:
            note = "You paired a number with a reason. Pause to hear their response."
        elif tactic == "ANCHOR" and "ANCHOR" in used:
            note = "You named a figure again. Explain why that figure matters."
        elif tactic == "CONCEDE" and "CONCEDE" in used:
            note = "You offered flexibility again. Pause and ask what they can change."
        elif tactic == "QUESTION" and "QUESTION" in used:
            note = "You asked again. Summarise what you heard and test a proposal."
        elif tactic == "TRADE" and "QUESTION" in used:
            note = "You moved from asking to trading. Does this meet their needs?"
        if (
            turn.assessment == "assessed"
            and turn.argument_strength in {"FAIR", "STRONG"}
            and not turn.moved
        ):
            note += " They held their offer despite your point."
        earlier_messages.setdefault(text, turn.number)
        notes.append({"number": turn.number, "tactic": tactic, "note": note})
        if tactic in _STRENGTHS and tactic not in used:
            strengths.append(f"In round {turn.number}, {_STRENGTHS[tactic]}")
        used.add(tactic)

    missed = []
    if "QUESTION" not in used:
        missed.append("Ask “Which term matters most to you?” before changing your ask.")
    if not gave_reason:
        if any(point.main for point in request.arguments):
            missed.append("Use your saved main point to explain the request.")
        else:
            missed.append("Give a concrete example that supports your request.")
    if len(request.items) > 1 and "TRADE" not in used:
        first, second = request.items[:2]
        missed.append(f"Offer a trade between {first.name} and {second.name}.")
    moved = next((turn.number for turn in request.rounds if turn.moved), None)
    if moved is not None:
        strengths.insert(
            0, f"Your point in round {moved} made them improve their offer."
        )
    return {
        "rounds": notes,
        "strengths": strengths[:3]
        or ["You took the first step by opening the conversation."],
        "missed": missed,
        "next_try": next_try(request),
    }


def _feedback(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    try:
        request = FeedbackRequest.model_validate_json(
            first_prompt(messages).partition("\n")[2]
        )
        output = offline_feedback(request)
    except ValueError:
        # Not a prompt from build_prompt: an answer the validator will reject.
        output = {"rounds": [], "strengths": [], "next_try": ""}
    args = json.dumps(output)
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


feedback_model = FunctionModel(_feedback, model_name="offline-feedback")
