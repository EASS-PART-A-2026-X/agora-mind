"""Deterministic offline models: no network, no key, no cost.

They stand in for a real model when AI_MODEL is unset, empty or "offline" (the
default stack, the e2e stack, CI and the eval baseline). They go through the
same agent, validators and limits as a real model.

The reply model reads the fixed header lines that app.reply_agent.build_prompt
puts first, so no user text can change what it says.

The feedback model reads the request (the JSON line that
app.feedback_agent.build_prompt puts last) and labels each round's tactic with
the first rule below that matches the user's message, lower-cased:

    1. ACCEPT       "i accept", "accept your offer", "accept this", "it's a
                    deal", "we have a deal", "you have a deal", "agreed",
                    "sounds good", "i agree"
    2. ALTERNATIVE  "walk away", "another offer", "other offer", "elsewhere",
                    "alternative", "another option", "other options",
                    "competitor"
    3. TRADE        "if you", "in exchange", "in return", "trade", "flexible on"
    4. CONCEDE      "i can go down", "i can go up", "i could go", "meet you",
                    "lower my", "come down", "compromise", "i can live with"
    5. ANCHOR       any digit (the message names a number)
    6. QUESTION     a "?"
    7. JUSTIFY      "because", "since", "given", "market", "experience",
                    "fair", "research", "evidence", "i bring"
    8. OTHER        anything else

The rest is fixed sentences chosen from the tactics and the verdicts, with no
numbers, so they always pass the number rule. A crude coach, but a
deterministic one: the eval baseline and the e2e stack depend on that.
"""

import json
import re

from pydantic_ai import ModelMessage, ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.schemas import FINAL_LINE

_HEADER = re.compile(
    r"\AROUND (?P<round>\d+) of 10\n"
    r"FINAL OFFER: (?P<final>yes|no)\n"
    r"YOUR OFFER THIS ROUND: (?P<offers>[^\n]*)\n"
)

_MIDDLE = (
    "I hear you, and I can move a little: my offer is {offers}.",
    "Fair point, so let me meet you partway at {offers}.",
    "You are making a case, and I can offer {offers}.",
)


def first_prompt(messages: list[ModelMessage]) -> str:
    for part in messages[0].parts:
        if isinstance(part, UserPromptPart):
            return str(part.content)
    return ""


def offline_reply(round_number: int, final: bool, offers: str) -> str:
    """One or two sentences that state the offer, by round."""
    if final:
        return f"My offer is {offers}. {FINAL_LINE}"
    if round_number == 1:
        return f"My starting offer is {offers}. What would make this work for you?"
    return _MIDDLE[(round_number - 2) % len(_MIDDLE)].format(offers=offers)


def _reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    header = _HEADER.match(first_prompt(messages))
    if header is None:  # not a prompt from build_prompt: answer something valid
        message = "Let's keep talking."
    else:
        message = offline_reply(
            int(header["round"]), header["final"] == "yes", header["offers"]
        )
    args = json.dumps({"message": message})
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


reply_model = FunctionModel(_reply, model_name="offline-reply")


# --- feedback ---

TACTIC_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "ACCEPT",
        (
            "i accept",
            "accept your offer",
            "accept this",
            "it's a deal",
            "we have a deal",
            "you have a deal",
            "agreed",
            "sounds good",
            "i agree",
        ),
    ),
    (
        "ALTERNATIVE",
        (
            "walk away",
            "another offer",
            "other offer",
            "elsewhere",
            "alternative",
            "another option",
            "other options",
            "competitor",
        ),
    ),
    ("TRADE", ("if you", "in exchange", "in return", "trade", "flexible on")),
    (
        "CONCEDE",
        (
            "i can go down",
            "i can go up",
            "i could go",
            "meet you",
            "lower my",
            "come down",
            "compromise",
            "i can live with",
        ),
    ),
)
_JUSTIFY = (
    "because",
    "since",
    "given",
    "market",
    "experience",
    "fair",
    "research",
    "evidence",
    "i bring",
)

NOTES = {
    "ANCHOR": "You named a number, which gives the talk a reference point.",
    "JUSTIFY": "You gave a reason, which makes your ask easier to accept.",
    "QUESTION": "You asked a question, which can show what matters to them.",
    "TRADE": "You offered something in exchange, which gives them a way to say yes.",
    "CONCEDE": "You moved toward them; make sure each move gets something back.",
    "ALTERNATIVE": "You mentioned another option, which shows you can walk away.",
    "ACCEPT": "You accepted the offer on the table.",
    "OTHER": "This message kept the talk going without a clear move.",
}
STRENGTHS = {
    "QUESTION": "You asked questions to learn what they need.",
    "JUSTIFY": "You backed your ask with reasons.",
    "ANCHOR": "You put a clear number on the table.",
    "TRADE": "You looked for a trade instead of only pushing.",
    "ALTERNATIVE": "You showed you had other options.",
}
DEFAULT_STRENGTH = "You kept the conversation going and stayed polite."


def tactic_of(message: str) -> str:
    """The offline label for one user message (the rules in the module docstring)."""
    text = message.lower()
    for tactic, phrases in TACTIC_RULES:
        if any(phrase in text for phrase in phrases):
            return tactic
    if re.search(r"\d", text):
        return "ANCHOR"
    if "?" in text:
        return "QUESTION"
    if any(word in text for word in _JUSTIFY):
        return "JUSTIFY"
    return "OTHER"


def offline_feedback(request: dict) -> dict:
    """A review built from the tactics and the verdicts, with no numbers."""
    tactics = [tactic_of(rnd["user_message"]) for rnd in request["rounds"]]
    used = set(tactics)
    strengths = [STRENGTHS[t] for t in STRENGTHS if t in used][:3]
    missed = []
    if "QUESTION" not in used:
        missed.append("Ask what they need before you name a number.")
    if "JUSTIFY" not in used:
        missed.append("Give a reason for your number, such as one of your main points.")
    if "TRADE" not in used:
        missed.append("Offer something small in exchange for a bigger move.")
    verdicts = {item["verdict"] for item in request["items"]}
    if request["outcome"] == "NO_DEAL":
        next_try = (
            "Next time, ask about their range early, so you know sooner "
            "whether a deal is possible."
        )
    elif "LEFT_ON_TABLE" in verdicts:
        next_try = (
            "Next time, hold your position a round or two longer before you accept."
        )
    else:
        next_try = "Next time, try the same plan at a harder level."
    return {
        "rounds": [
            {"number": rnd["number"], "tactic": tactic, "note": NOTES[tactic]}
            for rnd, tactic in zip(request["rounds"], tactics, strict=True)
        ],
        "strengths": strengths or [DEFAULT_STRENGTH],
        "missed": missed[:3],
        "next_try": next_try,
    }


def _feedback(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    try:
        request = json.loads(first_prompt(messages).splitlines()[-1])
        output = offline_feedback(request)
    except (ValueError, KeyError, IndexError, TypeError):
        # Not a prompt from build_prompt: an answer the validator will reject.
        output = {"rounds": [], "strengths": [], "next_try": ""}
    args = json.dumps(output)
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


feedback_model = FunctionModel(_feedback, model_name="offline-feedback")
