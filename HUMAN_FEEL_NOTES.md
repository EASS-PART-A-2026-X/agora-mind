# Agora Mind — human-feel notes (25 Dec 2026)

What changed, why, and what still feels generic. This is the working note
for the human-feel round; the changelog entries for the coordinator are in
`/tmp/human-feel-changelog.md` (CHANGELOG.md itself was not edited).

## What changed (short version)

- **Real-model path** (`ai-service/app/reply_agent.py`): both the `reply_agent`
  instructions and the local-Ollama `conversation_agent` instructions now
  describe a person, not a form letter — first person, varied openings,
  partial agreement before pushback, questions back, references to earlier
  rounds, tone by round (early = open/curious, late = firmer/closing), and
  few-shot GOOD/BAD examples. All examples are topic-agnostic (a number, a
  date, a result, a trade offered, something about their situation).
- **Offline path** (`ai-service/app/offline.py`): follow-ups are now picked
  to fit how the round landed (MOVED acknowledges and looks ahead, HEARD
  partly agrees and asks for more, HELD asks a genuine question with no
  budget line), late-round closing lines from round 8, and an echo mechanism
  (`_echo_lines`) that builds a follow-up around a content word — or a
  compound ("support window", "release checks") — the user actually used.
  Specifics are echoed in words, never numbers (the validator forbids
  numbers that are not in the offer).
- **Validator** (`ai-service/app/rules.py`): the near-repeat check now
  compares follow-ups, not whole replies — the reaction opening is framing
  shared by design, like the offer quote already was — and only a
  near-identical sentence counts (0.95). A new sentence-level check
  (`repeated_sentence`, 0.96) catches a single carried-over sentence.
  This fixed a real bug the verification found: two different tenure
  points ("I led ..." then "I saved ...") used to 502 the round, because
  the old whole-reply check counted the shared opening. The three
  near-identical tenure lines were also reworded so different points read
  differently.
- **Assessor** (`ai-service/app/assess_agent.py`): one added sentence — the
  evidence examples apply to any topic (price, deadlines, scope, terms),
  not only salary. Rating logic unchanged.
- **Scripted path** (`backend/app/counterpart.py`): CONCEDING grew 3 → 7
  lines, HOLDING 2 → 6, all topic-agnostic (partial agreement, genuine
  questions); `_pick` now varies with the user's message too (offers +
  message hash), still deterministic.
- **Evals**: two new non-salary reply cases (`vendor_deadline_scope`,
  `purchase_warranty_comparison`). All three eval gates still pass.

Nothing about the negotiation rules changed: one concession step max,
STRONG needs a specific fact, the status quo is never offered as an offer,
hold firm by default, never promise a future move.

## Live transcript A — salary (Roni's scenario)

Backend + ai-service (offline) over real HTTP, 25 Dec 2026. Tom, Salary
15,000 → target 22,000, Remote days 0 → 2, MEDIUM. No 502s; the attempt
closed DEAL at Salary 18,850, Remote days 1 day.

- You: Thanks for meeting me, Tom. I'd like to talk about my salary and remote days for next year.
- Tom: This is where we are now: Salary 15,000, Remote days 0 days. What change are you proposing, and why?
- You: I worked hard for 2 years, did all my missions on time and did extra hours.
- Tom: I hear your point, but my offer stays at Salary 15,000, Remote days 0 days. How do the extra hours show up in the work you deliver?
- You: Comparable salaries for my role are around 22,000 in the market.
- Tom: Fair point, so I can offer Salary 16,280, Remote days 0 days. What makes that comparison a close match to what we're discussing?
- You: If you can raise the salary, I can take the on-call weekend rota.
- Tom: Fair point, so I can offer Salary 17,570, Remote days 0.5 days. How does the on-call work show up in the terms?
- You: I led the migration to the new platform last quarter.
- Tom: Fair point, so I can offer Salary 18,850, Remote days 1 day. Which part of what you led should carry the most weight?
- You: I saved the team three weeks by automating the release checks.
- Tom: I hear your point, but my offer stays at Salary 18,850, Remote days 1 day. How did what you saved change things for the team?
- You: What would it take for us to agree on the remote days?
- Tom: My offer stays at Salary 18,850, Remote days 1 day. I'm looking at the whole compensation package.
- You: I have another offer, but I would rather stay here.
- Tom: I hear your point, but my offer stays at Salary 18,850, Remote days 1 day. How does that compare with your other option?

## Live transcript B — used car (non-salary)

Price 61,000 → target 55,000, Warranty months 1 → 12, MEDIUM. No 502s.

- You: Hi, is the price open on the car?
- Tom: This is where we are now: Price 61,000, Warranty months 1. I'd like a straightforward sale with clear terms.
- You: Comparable cars from other dealers come with a 12-month warranty.
- Tom: Fair point, so I can offer Price 60,180, Warranty months 2. What makes that comparison a close match to what we're discussing?
- You: The brakes were replaced last year and the service history is complete.
- Tom: My offer stays at Price 60,180, Warranty months 2. What change would make the biggest difference to you?
- You: If you can include the 12-month warranty, I can pay the full price today.
- Tom: Fair point, so I can offer Price 59,360, Warranty months 4. Which part of the exchange matters most to you?
- You: I have another car in mind, but I would rather buy this one.
- Tom: My offer stays at Price 59,360, Warranty months 4. What would convince me to look at that again?
- You: What would it take for us to agree?
- Tom: My offer stays at Price 59,360, Warranty months 4. Help me understand what makes that the right figure for you.
- You: Let me think about the warranty — what else could we adjust?
- Tom: My offer stays at Price 59,360, Warranty months 4. What haven't I heard yet that would change my mind?
- You: Is that really the best you can do?
- Tom: My offer stays at Price 59,360, Warranty months 4. We've talked through a lot now, so what would it take to close this?

## Before / after

| Situation | Before | After |
|---|---|---|
| Tenure point "led" | "What have you led that I should weigh most?" | "Which part of what you led should carry the most weight?" |
| Tenure "saved" after "led" (same conversation) | HTTP 502 "AI returned invalid output" — the round was blocked entirely | "How did what you saved change things for the team?" |
| Tenure "delivered" after "led"/"saved" | Same 502 risk | "Which of the things you delivered mattered most to the team?" |
| Weak argument, offer holds | "My offer stays at ... What would you change first?" (generic pool question, same shape most rounds) | "What would convince me to look at that again?" / "Help me understand what makes that the right figure for you." / "What haven't I heard yet that would change my mind?" |
| Rounds 8–10 | Same generic questions as round 2 | "We've talked through a lot now, so what would it take to close this?" |
| User mentions "the support window" | Generic question, no echo of their words | "Tell me more about support window." |
| Scripted reply (no AI service), conceding | 1 of 3 lines, picked by the offers alone | 1 of 7 lines, picked by offers + the user's message, e.g. "That lands with me. Here is a step toward you: ..." / "You've given me something to work with. How about ...?" |
| Real-model prompt | "Role-play the counterpart ... for example years of service, extra hours or missions finished" | Persona + speaking style + GOOD/BAD few-shot examples, topic-agnostic ("a number, a date, a result, a trade they offered, something about their situation") |

## What still feels generic, and why

- **The first sentence never varies on the offline path.** The reaction
  openings are pinned strings, so every MOVED reply starts "Fair point, so
  I can offer", every HEARD "I hear your point, but my offer stays at",
  every HELD "My offer stays at". Only the follow-up varies. A real person
  would open differently each time; here the template is the price of
  determinism (and the tests pin those openings).
- **The boss asks questions; it does not follow up on substance.** The
  offline boss has no understanding — it can ask "What did that saving
  change for the team?" but it cannot discuss the answer. Any point the
  user makes that is not tenure / market / trade / leave shaped gets a
  generic or echo question. The echo helps ("Tell me more about support
  window.") but it names the thing without engaging with it.
- **Echoes are word-level, not idea-level.** The echo mechanism picks a
  content word or compound from the message. It cannot tell a central point
  from a passing mention, and it cannot echo a number: the validator
  forbids numbers that are not in the offer, so the boss can never say
  "those 2 years" back — only "those years". That reads slightly evasive
  when the user's whole point is a number.
- **The real-model path is unverified live.** No Ollama model is installed
  on this machine, so the persona/few-shot prompt changes in
  `reply_agent.py` were verified through unit tests and the offline evals
  only, not against actual Gemma output. The 4B model may still fall back
  to generic phrasing; the 12B option in the changelog notes is the
  realistic next step for the live feel, and it needs a machine with
  ~10 GiB VRAM / 16 GB unified memory.
- **Tone-by-round is coarse.** Early/mid/late buckets change the
  instructions (real model) and the follow-up pool (offline), but the
  opening, the offer framing and the concession behaviour do not shift —
  the boss does not get audibly tireder, warmer or more hurried.
- **The assessor is cue-based.** Strength still follows regex cues
  (tenure/market/trade/alternative), so a genuinely novel argument phrased
  in words the cues do not know is rated WEAK however good it is. That
  bounds how human the negotiation can feel: the boss's ear is a checklist.
