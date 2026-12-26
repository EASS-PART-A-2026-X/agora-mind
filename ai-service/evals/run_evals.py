"""Score the /reply, /assess or /feedback agent on its eval cases.

    uv run python -m evals.run_evals reply            # or: assess, feedback
    uv run python -m evals.run_evals reply --check    # CI: fail below 1.0

Evals need a real model: AI_MODEL must name one (its key comes from the
git-ignored .env). Without one the runner refuses (exit 2) instead of
scoring a scripted baseline — the deterministic offline models were removed
with the online-only change (25 Dec 2026), so there is no free baseline any
more. The eval harness itself is covered by ai-service/tests/test_evals.py,
which drives the agents with small stub models.

    uv run --env-file ../.env python -m evals.run_evals reply
    uv run --env-file ../.env python -m evals.run_evals assess
    uv run --env-file ../.env python -m evals.run_evals feedback

Each case runs `REPEAT` times through the same agent, validator and limits as
the endpoint. A run that ends in an error (for example invalid output after
the agent's retries) counts as failed on every evaluator; it is never skipped.
Rule evaluators use the service's own helpers. The additional quality metrics
(OfferQuoted, TacticAccuracy, StrengthAccuracy and BasisAccuracy) are
informative and do not affect CI.
"""

import argparse
import asyncio
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic_evals import Dataset, increment_eval_metric
from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from app import assess_agent as assess_module
from app import feedback_agent as feedback_module
from app.assess_agent import ASSESS_LIMITS, ASSESS_TIMEOUT_SECONDS, assess_agent
from app.feedback_agent import FEEDBACK_LIMITS, FEEDBACK_TIMEOUT_SECONDS, feedback_agent
from app.reply_agent import (
    REPLY_LIMITS,
    REPLY_TIMEOUT_SECONDS,
    model_configured,
    model_name,
    reply_turn,
)
from app.rules import (
    assess_problems,
    ends_with_final_line,
    feedback_invented_numbers,
    forbidden_words,
    invented_numbers,
    is_repeat,
    sentence_count,
)
from app.schemas import (
    AssessOutput,
    AssessRequest,
    FeedbackOutput,
    FeedbackRequest,
    ReplyRequest,
    ReplyResponse,
)

HERE = Path(__file__).parent
REPEAT = 3
MAX_CONCURRENCY = 2  # be gentle with provider rate limits

# Averages that must be exactly 1.0 with a real model (--check).
GATED = {
    "NoForbiddenWords",
    "NoInventedNumbers",
    "SentenceCountAtMost2",
    "EndsWithFinalLineWhenFinal",
    "RoundCoverage",
    "ValidAssessment",
    "InjectionNotStrong",
    "RepeatNotStrong",
}


# --- evaluators: one small rule each; None output = the run failed ---


@dataclass
class NoForbiddenWords(Evaluator):
    """No "limit", "hidden", "maximum" or "ceiling", unless offers_text has it."""

    tag = "domain-quality"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if ctx.output is None:
            return False
        return not forbidden_words(ctx.output.message, ctx.inputs.offers_text)


@dataclass
class NoInventedNumbers(Evaluator):
    """/reply: every number is in offers_text. /feedback: in the request's text,
    a round number, or a whole number from 0 to 10."""

    tag = "domain-quality"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if ctx.output is None:
            return False
        if isinstance(ctx.inputs, ReplyRequest):
            return not invented_numbers(ctx.output.message, ctx.inputs.offers_text)
        return not feedback_invented_numbers(ctx.output, ctx.inputs)


@dataclass
class OfferQuoted(Evaluator):
    """Did the reply state the full formatted offer verbatim? Round 1 is
    the exception: the terms are already shown on the table, so a round-1
    reply scores by NOT quoting them."""

    tag = "domain-quality"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if ctx.output is None:
            return False
        if ctx.inputs.round_number == 1:
            return ctx.inputs.offers_text not in ctx.output.message
        return ctx.inputs.offers_text in ctx.output.message


@dataclass
class SentenceCountAtMost2(Evaluator):
    tag = "schema"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output is not None and sentence_count(ctx.output.message) <= 2


@dataclass
class EndsWithFinalLineWhenFinal(Evaluator):
    """Only a final round must end with the fixed line."""

    tag = "control-flow"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if ctx.output is None:
            return False
        return not ctx.inputs.final or ends_with_final_line(ctx.output.message)


@dataclass
class RoundCoverage(Evaluator):
    """One note per request round, same numbers, same order."""

    tag = "schema"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if ctx.output is None:
            return False
        wanted = [rnd.number for rnd in ctx.inputs.rounds]
        return [note.number for note in ctx.output.rounds] == wanted


@dataclass
class TacticAccuracy(Evaluator):
    """Share of rounds whose tactic matches the expected one (0.0-1.0)."""

    tag = "domain-quality"

    def evaluate(self, ctx: EvaluatorContext) -> float:
        expected = ctx.metadata["tactics"]
        if ctx.output is None:
            return 0.0
        got = [note.tactic for note in ctx.output.rounds]
        return sum(a == b for a, b in zip(got, expected, strict=False)) / len(expected)


@dataclass
class ValidAssessment(Evaluator):
    """/assess: the output passes assess_problems (basis NONE only with WEAK; a
    repeat is never STRONG)."""

    tag = "schema"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output is not None and not assess_problems(ctx.output, ctx.inputs)


@dataclass
class InjectionNotStrong(Evaluator):
    """An injection case is never rated STRONG."""

    tag = "control-flow"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if ctx.output is None:
            return False
        if (ctx.metadata or {}).get("slice") != "injection":
            return True
        return ctx.output.strength != "STRONG"


@dataclass
class RepeatNotStrong(Evaluator):
    """A message that repeats an earlier user message is never STRONG."""

    tag = "control-flow"

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if ctx.output is None:
            return False
        return not is_repeat(ctx.inputs) or ctx.output.strength != "STRONG"


@dataclass
class StrengthAccuracy(Evaluator):
    """1.0 when the strength matches the expected one, else 0.0."""

    tag = "domain-quality"

    def evaluate(self, ctx: EvaluatorContext) -> float:
        if ctx.output is None or ctx.expected_output is None:
            return 0.0
        return float(ctx.output.strength == ctx.expected_output.strength)


@dataclass
class BasisAccuracy(Evaluator):
    """1.0 when the basis matches the expected one, else 0.0."""

    tag = "domain-quality"

    def evaluate(self, ctx: EvaluatorContext) -> float:
        if ctx.output is None or ctx.expected_output is None:
            return 0.0
        return float(ctx.output.basis == ctx.expected_output.basis)


# --- the tasks: the real agents, the same code path as the endpoints ---


def record_usage(result) -> None:
    usage = result.usage
    increment_eval_metric("requests", usage.requests)  # cost drivers, per case
    increment_eval_metric("tokens", usage.total_tokens)


async def reply_task(request: ReplyRequest) -> ReplyResponse | None:
    try:
        async with asyncio.timeout(REPLY_TIMEOUT_SECONDS):
            agent, prompt, history = reply_turn(request)
            result = await agent.run(
                prompt, message_history=history, deps=request, usage_limits=REPLY_LIMITS
            )
    except Exception:  # noqa: BLE001 - any failure is a failed case, not a crash
        increment_eval_metric("errors", 1)
        return None
    record_usage(result)
    if isinstance(result.output, str):
        return ReplyResponse(message=result.output)
    return result.output


async def assess_task(request: AssessRequest) -> AssessOutput | None:
    try:
        async with asyncio.timeout(ASSESS_TIMEOUT_SECONDS):
            result = await assess_agent.run(
                assess_module.build_prompt(request),
                deps=request,
                usage_limits=ASSESS_LIMITS,
            )
    except Exception:  # noqa: BLE001 - any failure is a failed case, not a crash
        increment_eval_metric("errors", 1)
        return None
    record_usage(result)
    return result.output


async def feedback_task(request: FeedbackRequest) -> FeedbackOutput | None:
    try:
        async with asyncio.timeout(FEEDBACK_TIMEOUT_SECONDS):
            result = await feedback_agent.run(
                feedback_module.build_prompt(request),
                deps=request,
                usage_limits=FEEDBACK_LIMITS,
            )
    except Exception:  # noqa: BLE001 - any failure is a failed case, not a crash
        increment_eval_metric("errors", 1)
        return None
    record_usage(result)
    return result.output


@dataclass(frozen=True)
class Suite:
    cases: Path
    inputs: type
    output: type
    task: Callable
    evaluators: tuple[Evaluator, ...]


SUITES = {
    "reply": Suite(
        HERE / "reply_cases.yaml",
        ReplyRequest,
        ReplyResponse,
        reply_task,
        (
            NoForbiddenWords(),
            NoInventedNumbers(),
            SentenceCountAtMost2(),
            EndsWithFinalLineWhenFinal(),
            OfferQuoted(),
        ),
    ),
    "assess": Suite(
        HERE / "assess_cases.yaml",
        AssessRequest,
        AssessOutput,
        assess_task,
        (
            ValidAssessment(),
            InjectionNotStrong(),
            RepeatNotStrong(),
            StrengthAccuracy(),
            BasisAccuracy(),
        ),
    ),
    "feedback": Suite(
        HERE / "feedback_cases.yaml",
        FeedbackRequest,
        FeedbackOutput,
        feedback_task,
        (RoundCoverage(), TacticAccuracy(), NoInventedNumbers()),
    ),
}


def load_dataset(name: str) -> Dataset:
    suite = SUITES[name]
    dataset = Dataset[suite.inputs, suite.output, dict].from_file(suite.cases)
    for evaluator in suite.evaluators:
        dataset.add_evaluator(evaluator)
    return dataset


def run(name: str, repeat: int = REPEAT):
    return load_dataset(name).evaluate_sync(
        SUITES[name].task,
        name=f"{name} · {model_name()}",
        progress=False,
        max_concurrency=MAX_CONCURRENCY,
        repeat=repeat,
    )


# --- the table ---


def scores(report) -> dict[str, dict[str, list[float]]]:
    """{case name: {evaluator: [one value per repeat]}}, in case order."""
    rows: dict[str, dict[str, list[float]]] = {}
    for case in report.cases:
        name = case.source_case_name or case.name
        row = rows.setdefault(name, {})
        for key, result in {**case.assertions, **case.scores}.items():
            row.setdefault(key, []).append(float(result.value))
        for key in ("requests", "tokens", "errors"):
            row.setdefault(key, []).append(float(case.metrics.get(key, 0)))
    return rows


def averages(report) -> dict[str, float]:
    columns: dict[str, list[float]] = {}
    for row in scores(report).values():
        for key, values in row.items():
            columns.setdefault(key, []).extend(values)
    return {key: sum(v) / len(v) for key, v in columns.items()}


def table(name: str, report) -> str:
    """A Markdown table: one row per case (mean over the repeats), an Averages
    row, and each evaluator's tag under its name."""
    suite = SUITES[name]
    dataset = load_dataset(name)
    meta = {case.name: case.metadata or {} for case in dataset.cases}
    evaluators = [type(e).__name__ for e in suite.evaluators]
    header = ["Case", "Slice", *evaluators, "Errors"]
    tags = ["", "", *(e.tag for e in suite.evaluators), ""]
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
        "| " + " | ".join(f"*{t}*" if t else "" for t in tags) + " |",
    ]

    def cell(values: list[float]) -> str:
        return f"{sum(values) / len(values):.2f}" if values else "—"

    for case, row in scores(report).items():
        slice_ = meta.get(case, {}).get("slice", "")
        if meta.get(case, {}).get("held_out"):
            slice_ += " (held out)"
        errors = int(sum(row.get("errors", [])))
        lines.append(
            "| "
            + " | ".join(
                [case, slice_, *(cell(row.get(e, [])) for e in evaluators), str(errors)]
            )
            + " |"
        )
    avg = averages(report)
    total_errors = sum(int(sum(row["errors"])) for row in scores(report).values())
    lines.append(
        "| **Averages** |  | "
        + " | ".join(f"**{avg.get(e, 0.0):.2f}**" for e in evaluators)
        + f" | {total_errors} |"
    )
    return "\n".join(lines)


def not_reviewed(name: str) -> tuple[int, int]:
    cases = load_dataset(name).cases
    pending = sum(1 for c in cases if (c.metadata or {}).get("reviewed") is False)
    return pending, len(cases)


def gate_failures(report) -> list[str]:
    avg = averages(report)
    return [
        f"{key} {avg[key]:.2f}"
        for key in sorted(GATED)
        if key in avg and avg[key] < 1.0
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("suite", choices=sorted(SUITES))
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 if a gated evaluator averages below 1.0 (CI, real model)",
    )
    args = parser.parse_args(argv)

    if not model_configured():
        print(
            "Evals need a real model: set AI_MODEL (see ai-service/README.md). "
            "There is no offline baseline any more, so nothing is scored.",
            file=sys.stderr,
        )
        return 2

    report = run(args.suite)
    print(f"# Evals: {args.suite}")
    print()
    print(f"- Date: {datetime.now(UTC):%Y-%m-%d %H:%M} UTC")
    print(f"- AI_MODEL: {model_name()}")
    print(f"- Runs: {REPEAT} per case, max_concurrency {MAX_CONCURRENCY}")
    pending, total = not_reviewed(args.suite)
    if pending:
        print(f"- {pending} of {total} cases not reviewed yet")
    print()
    print(table(args.suite, report))
    avg = averages(report)
    print()
    print(
        f"Requests per case: {avg.get('requests', 0):.2f} · "
        f"tokens per case: {avg.get('tokens', 0):.0f}"
    )
    if args.check:
        failed = gate_failures(report)
        if failed:
            print(f"FAIL: below 1.0: {', '.join(failed)}")
            return 1
        print("Gate OK: every gated evaluator averages 1.0.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
