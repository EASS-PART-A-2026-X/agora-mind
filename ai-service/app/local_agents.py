"""Gemma's existing prompts, schemas and validators, built for quota fallback.

Cloud and local output shapes differ. Separate agents preserve both paths;
changing only the model on a cloud agent would send Gemma the wrong schema.
"""

from dataclasses import dataclass
from functools import lru_cache

from pydantic_ai import Agent, NativeOutput
from pydantic_ai.capabilities import Hooks

from app import assess_agent as assess
from app import feedback_agent as feedback
from app import reply_agent as reply
from app.schemas import AssessOutput, AssessRequest, FeedbackOutput, FeedbackRequest


@dataclass(frozen=True)
class LocalAgents:
    reply: Agent
    assess: Agent
    feedback: Agent


@lru_cache(maxsize=1)
def local_agents(model_name: str) -> LocalAgents:
    """Called inside select_fallback, after the local URL has been checked."""
    model = reply.build_model()
    conversation = Agent(
        model,
        output_type=NativeOutput(
            reply.LocalReaction, template=reply.LOCAL_SCHEMA_TEMPLATE
        ),
        deps_type=reply.ReplyRequest,
        instructions=reply.conversation_context,
        model_settings={"temperature": 0.25, "max_tokens": 320},
        retries=2,
    )
    conversation.output_validator(reply.judge_topic)
    conversation.output_validator(reply.check_conversation)
    assessment = Agent(
        model,
        output_type=NativeOutput(AssessOutput),
        deps_type=AssessRequest,
        instructions=assess.INSTRUCTIONS,
        model_settings={"temperature": 0.0, "max_tokens": 64},
        retries=2,
    )
    assessment.output_validator(assess.check_assessment)
    coach = Agent(
        model,
        output_type=NativeOutput(FeedbackOutput, template=reply.LOCAL_SCHEMA_TEMPLATE),
        deps_type=FeedbackRequest,
        capabilities=[Hooks(before_model_request=feedback.constrain_round_count)],
        instructions=feedback.INSTRUCTIONS,
        model_settings={"temperature": 0.1, "max_tokens": 1200},
        retries=2,
    )
    coach.output_validator(feedback.check_feedback)
    return LocalAgents(conversation, assessment, coach)
