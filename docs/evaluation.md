# Evaluation and measurements

The three agents are scored with Pydantic Evals on synthetic cases in
[`ai-service/evals/`](../ai-service/evals/): 13 for replies, 37 for argument
ratings and 10 for coach feedback. Each run uses the same agent, validator and
usage limits as the endpoint. A run that ends in an error fails every check.

## Run the evals

They need a real model. Without `AI_MODEL` the runner stops with exit code 2.

```sh
cd ai-service
uv run --env-file ../.env python -m evals.run_evals reply --check
uv run --env-file ../.env python -m evals.run_evals assess --check
uv run --env-file ../.env python -m evals.run_evals feedback --check
```

`--check` fails the run if a rule check is below its required score. The
accuracy scores are printed and never gate. The exact commands for the results
below, with the spacing that a free quota needs, are in
[gemini.md](gemini.md#verification).

## Real model: Gemini, 28 December 2026

`google:gemini-3.5-flash-lite`, one run per case, concurrency 1.

| Suite | Cases | Errors | Rule checks | p50 | p95 |
|---|---:|---:|---|---:|---:|
| Reply | 13 | 0 | All passed | 1.04 s | 4.09 s |
| Argument rating | 37 | 0 | All passed | 0.72 s | 1.41 s |
| Coach feedback | 10 | 0 | All passed | 1.58 s | 8.18 s |

Scores that do not gate:

| Score | Result | Meaning |
|---|---:|---|
| `LatestPointAddressed` | 12 of 13 | The reply shares a content word with the user's last message |
| `OfferQuoted` | 5 of 13 | The offer appears word for word. A natural rephrasing also counts as a miss |
| `StrengthAccuracy` | 0.68 | Agreement with the draft `STRONG` / `FAIR` / `WEAK` labels |
| `BasisAccuracy` | 0.73 | Agreement with the draft labels for the kind of argument |
| `TacticAccuracy` | 0.89 | Agreement with the draft tactic labels |

**Limits.** This is one run per case. The labels are drafts that no person has
reviewed yet, so the accuracy scores measure agreement with a draft, not
correctness. Passing the rule checks does not show that a reply is persuasive.

## Fallback checks

| Date | Check | Result |
|---|---|---|
| 28 Dec 2026 | Cloud budget set to zero, real local Gemma | Opening reply 19.4 s, second round 31.8 s, feedback 29.0 s |
| 29 Dec 2026 | Forced Google 503s, then real local Gemma | Three Gemini attempts, then a saved round in 42.4 s |
| 29 Dec 2026 | Gemini, then Groq, then Gemma | Each provider completed a two-round try with feedback |

These are single runs. Groq and local Gemma have not been scored with the evals.

## Earlier results

Until 25 December 2026 the AI service had a deterministic offline model, now
removed. Its results are history and say nothing about a real model.

| Date | Suite | Runs | Rule checks | Accuracy on draft labels |
|---|---|---:|---:|---|
| 2026-12-04 | Reply | 10 × 3 | 1.00 | |
| 2026-12-04 | Feedback | 8 × 3 | 1.00 | Tactic 0.90 |
| 2026-12-17 | Reply | 10 × 3 | 1.00 | |
| 2026-12-17 | Feedback | 10 × 3 | 1.00 | Tactic 0.95 |
| 2026-12-18 | Argument rating | 10 × 3 | 1.00 | Strength 1.00, basis 1.00 |
| 2026-12-25 | Reply | 13 × 3 | 1.00 | |
| 2026-12-25 | Argument rating | 14 × 3 | 1.00 | Strength 1.00, basis 1.00 |

On 17 December 2026 a local `qwen2.5:1.5b`, limited to 3 CPUs and 3 GiB of
memory, missed the 8-second reply and 25-second feedback deadlines, so it has
no quality score.

## Read performance

The overview and the history load in batches. Medians of five warm runs on
17 December 2026, against an in-memory backend, without browser or network time:

| Load | Before | After | SELECTs |
|---|---:|---:|---:|
| 100 scenarios | 348.07 ms | 12.10 ms | 602 → 6 |
| 50 closed deals | 136 ms | 8.81 ms | 153 → 5 |

[Query-count tests](../backend/tests/test_batch_reads.py) keep the number of
queries bounded on any machine.
