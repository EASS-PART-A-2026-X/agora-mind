"""CI only: the real AI service with a scripted model in place of a provider.

GitHub's runners have no Gemma and CI holds no provider key. The endpoints,
prompts, validators and limits are the real ones; only the model's answers are
fixed rules. It says nothing about the quality of a real model.
"""

import re

import uvicorn
from pydantic_ai import ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel

from app import main
from app.assess_agent import assess_agent
from app.feedback_agent import feedback_agent
from app.reply_agent import reply_agent
from app.schemas import FINAL_LINE, FeedbackRequest

ALTERNATIVE = re.compile(r"competing offer|another (?:offer|seller|company)")
TRADE = re.compile(r"in exchange|in return")
REASON = re.compile(r"because|market|i (?:led|saved|delivered)|results|experience")
OPENINGS = {
    "MOVED": "Fair point about {topic}, so I can offer",
    "HEARD": "I hear your point about {topic}, but my offer stays at",
    "HELD": "My offer stays at",
    "NONE": "My offer is",
}
QUESTIONS = (
    "What matters most to you here?",
    "Which part is hardest for you to accept?",
    "How would that work on your side?",
    "What could you give in return?",
    "Who else needs to agree to this?",
    "When do you need an answer?",
    "What would make this easy to sign?",
    "Where do you see room to meet?",
    "Why is that the right figure for you?",
    "Shall we settle it on these terms?",
)


def prompt_of(messages):
    parts = messages[0].parts
    return str(next(p.content for p in parts if isinstance(p, UserPromptPart)))


def field(prompt, name):
    return re.search(rf"^{name}:? ?(.*)$", prompt, re.MULTILINE).group(1)


def answer(info, **values):
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, values)])


def reply(messages, info):
    prompt = prompt_of(messages)
    number = int(re.search(r"^ROUND (\d+)", prompt).group(1))
    question = QUESTIONS[number - 1]
    if number == 1:
        return answer(info, message=f"Thanks for raising this. {question}")
    said = prompt.split("<<<\n", 1)[1].rsplit("\n>>>", 1)[0]
    words = re.findall(r"[a-z]{5,}", said.lower())
    opening = OPENINGS[field(prompt, "REACTION")].format(
        topic=max(words, key=len, default="this")
    )
    final = field(prompt, "FINAL OFFER") == "yes"
    offers = field(prompt, "YOUR OFFER THIS ROUND")
    return answer(
        info, message=f"{opening} {offers}. {FINAL_LINE if final else question}"
    )


def assess(messages, info):
    said = prompt_of(messages).split("<<<\n", 1)[1].lower()
    if ALTERNATIVE.search(said):
        return answer(info, strength="STRONG", basis="ALTERNATIVE")
    if TRADE.search(said):
        return answer(info, strength="STRONG", basis="TRADE")
    if REASON.search(said):
        return answer(info, strength="STRONG", basis="EVIDENCE")
    return answer(info, strength="WEAK", basis="NONE")


def feedback(messages, info):
    prompt = prompt_of(messages)
    request = FeedbackRequest.model_validate_json(prompt[prompt.index("{") :])

    def tactic(said):
        if ALTERNATIVE.search(said.lower()):
            return "ALTERNATIVE"
        if TRADE.search(said.lower()):
            return "TRADE"
        if REASON.search(said.lower()):
            return "JUSTIFY"
        return "QUESTION" if said.endswith("?") else "OTHER"

    return answer(
        info,
        rounds=[
            {
                "number": turn.number,
                "tactic": tactic(turn.user_message),
                "note": "You kept the conversation going.",
            }
            for turn in request.rounds
        ],
        strengths=["You stayed clear and polite."],
        missed=["You could give a concrete reason earlier."],
        next_try="Open with your strongest reason.",
    )


@main.app.middleware("http")
async def scripted(request, call_next):
    with (
        reply_agent.override(model=FunctionModel(reply)),
        assess_agent.override(model=FunctionModel(assess)),
        feedback_agent.override(model=FunctionModel(feedback)),
    ):
        return await call_next(request)


if __name__ == "__main__":
    uvicorn.run(main.app, host="0.0.0.0", port=8001)
