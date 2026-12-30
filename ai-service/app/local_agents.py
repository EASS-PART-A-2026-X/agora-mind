"""The backup providers' agents: the same prompts, schemas and validators.

Output shapes and settings differ per provider and are fixed when an agent is
built. Separate agents preserve each path; changing only the model on the
primary's agent would send Gemma the wrong schema, and Groq Gemini's settings.
"""

from dataclasses import dataclass
from functools import lru_cache

from pydantic_ai import Agent, NativeOutput
from pydantic_ai.capabilities import Hooks

from app import assess_agent as assess
from app import feedback_agent as feedback
from app import reply_agent as reply
from app.model_routing import active_model, using_fallback, using_local_fallback
from app.schemas import AssessOutput, AssessRequest, FeedbackOutput, FeedbackRequest


@dataclass(frozen=True)
class BackupAgents:
    reply: Agent
    assess: Agent
    feedback: Agent


@lru_cache(maxsize=1)
def local_agents(model_name: str) -> BackupAgents:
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
    return BackupAgents(conversation, assessment, coach)


@lru_cache(maxsize=1)
def groq_agents(model_name: str) -> BackupAgents:
    """The agents AI_MODEL=groq:... would build at startup. Called while the
    Groq model is selected, which decides the output shape and the settings."""
    model = reply.build_model()
    conversation = Agent(
        model,
        output_type=reply.structured_output(reply.ReplyResponse),
        deps_type=reply.ReplyRequest,
        instructions=reply.INSTRUCTIONS,
        model_settings=reply.generation_settings({"max_tokens": 256}),
        retries=2,
    )
    conversation.output_validator(reply.check_reply)
    assessment = Agent(
        model,
        output_type=reply.structured_output(AssessOutput),
        deps_type=AssessRequest,
        instructions=assess.INSTRUCTIONS,
        model_settings=reply.generation_settings({"max_tokens": 64}),
        retries=2,
    )
    assessment.output_validator(assess.check_assessment)
    coach = Agent(
        model,
        output_type=reply.structured_output(FeedbackOutput),
        deps_type=FeedbackRequest,
        instructions=feedback.INSTRUCTIONS,
        model_settings=reply.generation_settings(),
        retries=2,
    )
    coach.output_validator(feedback.check_feedback)
    return BackupAgents(conversation, assessment, coach)


def backup_agents() -> BackupAgents | None:
    """The selected backup's agents, or None while the primary is selected."""
    if not using_fallback():
        return None
    name = active_model()
    return local_agents(name) if using_local_fallback() else groq_agents(name)
