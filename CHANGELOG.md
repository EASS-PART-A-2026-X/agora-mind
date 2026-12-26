# Agora Mind — Round 6: character limits with a WhatsApp-style counter (26 Dec 2026)

Roni asked whether user input needs a character limit and approved generous
ones, with one UX requirement: like WhatsApp, the limit indicator is visible
only when approaching the threshold — never for a normal message. No design
restyle (he is changing the design himself later); the counter fits the
current design. Verified with the stub AI service and Playwright (desktop
1280×800, mobile 390×844, under `verification/shots-round6/`).

## The limits

- **A round message: 500 characters** — the chat input in the practice room,
  both fork dialogs, and the unsent-message box.
- **A saved argument: 300 characters** — the new-argument and edit-argument
  forms (the backend already capped it here; the frontend now stops typing
  there too).
- **Scenario notes (context): 1,000 characters** — the Notes field in the
  edit dialog.
- **Scenario title: unchanged at 120 characters** (the existing backend
  limit; no frontend counter was added for it, so typing there behaves
  exactly as before).

## How the counter behaves

- **Invisible for a normal message.** The count appears only in the last
  50 characters (30 for a saved argument) — "40 left" in the page's muted
  tone — and turns into the warning colour in the last 20. At the limit
  the input stops accepting characters and shows a short, friendly message:
  "That's the limit for one message — keep it short and strong." (and the
  matching lines for an argument and for notes).
- **A paste longer than the limit keeps the first N characters and shows
  the message.** Streamlit's own `max_chars` rejects an over-limit change
  wholesale — a real paste of 600 characters into an empty 500-character
  input inserted nothing at all (verified live). The counter script now
  intercepts the paste, cuts it to fit, and hands Streamlit a change it
  accepts, so the first N characters land and the message shows.
- **Streamlit's own "N/500" count is hidden.** With `max_chars` set,
  Streamlit always shows its own count inside the chat input, even for a
  short message ("33/500") — which breaks Roni's "only when approaching"
  rule. It is hidden with one CSS rule (`#stChatInputInstructions`); the
  WhatsApp-style counter below the input is the only count shown.
- **Chips and drafts respect the limit.** A suggestion chip or the draft
  suggestion fills the input truncated to the limit (`fit_to_limit`), so a
  filled-in suggestion can never break the cap; a 300-character argument
  pill fills the input in full. The counter updates on the filled text.

## Enforcement in both places

- **Frontend:** `max_chars` on every limited input plus the live counter
  (a small script injected the same way as the existing scroll script, with
  a `MutationObserver` and an `input` listener). The counter script only
  writes to the page when something actually changed — see the bug below.
- **Backend:** the same limits in `backend/app/models.py` (`RoundCreate`
  / `ForkCreate` `user_message` 500, `ScenarioCreate`/`ScenarioUpdate`
  `context` 1000; `ArgumentCreate`/`ArgumentUpdate` already 300). Over-limit
  values are rejected with 422, never silently truncated. The ai-service
  keeps its 2000-character ceiling (the backend never sends it more than
  500, so the fit holds); the contract tests now assert fit, not equality.

## Bug found while verifying: the counter froze the page (fixed)

The first version of the counter script froze the practice room at 100%
CPU: `update()` assigned `el.textContent` inside a `MutationObserver`
callback that observes the whole subtree, and assigning `textContent`
replaces the text node even for an identical string — which fires another
mutation, which re-runs the scan, forever. The renderer spun at 100% and
every browser call hung (found via the renderer's CPU time, then fixed).
Every DOM write in `update()` is now guarded — it only writes when the
value actually changed — and the page stays responsive at every state
(checked live: the counter appears, the page answers `1 + 1` for 5 seconds
afterwards, and the limit message shows without a freeze).

## Verification

- Backend: **886 passed**. AI-service: **246 passed**. Frontend: **388
  passed**. Ruff clean in all three.
- Playwright, all 34 checks passed (`verification/screenshots_round6.py`):
  short message with no counter visible (and Streamlit's built-in count
  hidden), counter at 40 left, warning colour at 15 left, friendly message
  at the limit with further typing adding nothing, a real clipboard paste
  of 600 characters kept to 500 with the message shown, the room still
  working afterwards, the argument counter at 20 left and at 300, the Notes
  counter at 40 left and at 1000, the same three chat-input states on mobile
  (390×844), and the backend's 422s live (501-character round, 1001-character
  notes, 301-character argument) against a 500-character round accepted
  with 201.
- No "Warranty" anywhere in the room, no message index, no status bar, no
  revealed-line section — re-checked live; no design restyle.
- Screenshots: `verification/shots-round6/` — `01` short message (no
  counter), `02` near the limit, `03` at the limit, `04` paste truncated,
  `05` argument at the limit, `06`/`07` Notes near/at the limit, `08`–`10`
  mobile short/near/at the limit.

## Notes

- The AGENTS.md house rule "never edit a test to make it pass" was
  overridden for this round (as in rounds 4–5): the limits changed by
  design, so the tests that pinned the old 2000-character limits were
  updated to the new behaviour (`test_round_of_2000_chars_is_accepted` →
  500, `test_scenario_text_lengths` context 2000 → 1000, the "very-long"
  any-input case 2000 → 500, contract assertions to fit-not-equality).
- The setup chat's own inputs (title, counterpart, item names) keep their
  backend-only limits with no frontend counter: adding `max_chars` there
  without a counter would stop typing with no explanation.
- Honest gaps, unchanged from round 5: no real reply times measured on
  Roni's Mac mini M1; Docker e2e tests never run (no Docker on this VM);
  real Ollama/Gemma behaviour unverified live; the desktop hero still crops
  Athena's spear hand (he is changing the design himself).

# Agora Mind — Round 5: bugs, information diet, faster replies and feedback (26 Dec 2026)

Roni's instruction after testing round 4: he will change the design
himself later, so this round restyles nothing. It fixes every bug a full
end-to-end sweep found, removes information the user does not need, and
makes the model answer faster in the reply and in the feedback coach.
Verified with the stub AI service and Playwright (desktop 1600×900 and
1280×800, mobile 390×844, under `verification/shots-round5/`), including
the 503 path with the AI stopped.

## Bugs found and fixed

- **An example's difficulty, counterpart role and traits were dropped at
  creation (medium).** Picking the EASY car example created a MEDIUM
  negotiation with no role and no traits: `prefill_from_example` copied
  title, counterpart, kind, items, arguments and context but not
  `difficulty`/`counterpart_role`/`counterpart_traits`, `create_from_setup`
  never passed `difficulty`, and `api.create_scenario` had no role/traits
  parameters. Now the prefill carries all three, the create call sends
  them, and "Before you start" defaults to the example's level (the car
  is Easy · 3 rounds, with "Private seller" and "Patient · Knows the
  market" in the room). A set-up typed from scratch still sends no
  difficulty, role or traits — the backend default (MEDIUM) and "Before
  you start" are unchanged for it. Verified live (screenshot
  `13-1280-car-room.png`) and by new tests in `frontend/tests/test_app.py`
  and `frontend/tests/test_api.py`; the old assertion in
  `test_setup_example_prefills_review_and_create` that pinned the dropped
  difficulty was updated to assert the new behaviour.
- **The duplicate "Ask for a raise" in the example picker was already
  fixed in round 4 — verified, not reproduced.** The home cards and the
  set-up picker show ten distinct labels ("Ask for a raise" vs
  "Negotiate a job offer"). No change.
- **The leave-creation dialog works from every tab — re-verified, no
  regression.** Real clicks mid-creation, before the first answer, from
  Home, My negotiations and How it works all show the dialog
  (screenshots `03-leave-dialog-*.png`).
- **The 503 / AI-unavailable path works — re-verified with the AI really
  stopped.** With the stub AI killed, the backend reports
  `ai_service.available: false` (after its 10 s health cache expires) and
  the home page shows the plain-words notice ("Something went wrong, so
  live practice is paused for now…") with no docker/compose words, while
  the negotiations list still loads read-only (screenshot
  `22-1280-ai-unavailable.png`). When the AI comes back, the notice
  clears after the same cache window.
- **The How-it-works video loads (the earlier check failure was the
  check, not the app).** The 1.2 MB video bytes take a moment to reach
  the player; the script now waits for the `<video>` element instead of
  counting it immediately.
- **No "Warranty" anywhere, no round-1 terms statement, no revealed-line
  section, no "What to take into your next conversation" card.** All
  asserted live in the sweep; the car round-1 reply is the static
  fallback and the salary room shows the static "Their starting terms
  are on the table" caption.
- **No horizontal overflow at 1600×900, 1280×800 or 390×844** on any
  screen checked (home, set-up, before-you-start, room, outcome,
  feedback, My negotiations, How it works).
- **Draft suggestion fills the input without sending; fork creates a new
  try; "Show the track" opens; Accept stays disabled while the table
  holds the start values.** All verified live; the fork notice text is
  deliberately absent (no status bar anywhere) — the new try opening is
  the confirmation.

## Information removed (info diet)

- **"Current terms" summary badge under round-1 replies.** It restated
  values already shown twice: the per-item chips under the reply and the
  "Where things stand now" panel. The per-item chips stay.
- **"No date yet" second line on not-started rows in My Negotiations.**
  It said nothing a row without a meeting needs to say; "Meeting on …"
  still shows when a meeting exists.
- **The coach's tip in the room** ("Tip: use Manage saved arguments to
  turn your own points into quick replies."). "Manage saved arguments"
  is already the expander right below the quick replies.
- **"End whenever you're ready" / "N rounds left" captions in the room
  header.** The round meter and "Round X of N" already say where you
  are.
- **The track card's summary sentence** ("Every offer is within your
  acceptable range." / "They moved on N of N items this round." /
  "They didn't move this round."). The bars and their legend already
  show the move; the sentence only restated them.
- **"You can change the draft before you send it."** caption under a
  draft suggestion. The draft sits in the input, editable by definition.
- **The duplicated "For example, if you redo…" caption on "Before you
  start"** (it repeated the practice note above it).
- **"Three steps: pick what to practise…" intro on How it works.** The
  three step subheads say the same.
- Kept, but flagged as borderline: the track-strip per-item captions
  ("Starting value X · Your target Y" duplicate the offer line and the
  bar, but are the only start/target numbers in the strip); the outcome
  "moved them in X of Y rounds" caption; the on-the-table "Decide on
  this offer" caption, duplicated at the bottom decision row.

## Speed: reply and feedback coach

- **Instructions trimmed** (measured on the `INSTRUCTIONS` constant,
  round 4 → round 5): assess 459 → 329 words (−28%), reply 524 → 467
  words (−11%), feedback 298 → 276 words (−7%). All rules kept
  (persona, round-1 rule, reaction meanings, rating rules, the pinned
  feedback attribution sentence).
- **Output caps on the local Ollama path:** assess `max_tokens=64` (two
  enums), reply `max_tokens=256` (replies are ≤400 characters),
  feedback `max_tokens=1200` (about 700 tokens of review at most — this
  bounds the slowest call in the app). The non-local path keeps its
  token limits.
- **`/assess` no longer receives the counterpart's words.** Its history
  now carries only the user's messages (`counterpart: ""`): the rating
  judges the user's argument and whether it repeats an earlier one, so
  the counterpart's replies doubled the prompt for no signal. A backend
  test pins the new request body.
- **Feedback is the slowest call because it re-reads the whole try and
  writes the longest answer** (a note per round plus strengths, missed
  points and a next try). The 1,200-token cap and the trimmed
  instructions bound it; `FEEDBACK_LIMITS` (20,000 tokens) was left
  alone — a 10-round try fits in it several times over. A smaller model
  would speed the coach up but weaken the boss too, since one model
  serves every endpoint. Keep-alive (`OLLAMA_KEEP_ALIVE=30m ollama
  serve`) helps feedback as well as replies after a pause.
- **Not done, deliberately:** streaming (the whole reply and the whole
  feedback must pass the output validator before display — a
  streamed-then-rejected reply would have shown invalid text, possibly
  with invented numbers, that the app then had to take back); running
  `/assess` and `/reply` in parallel (the reply's reaction depends on
  the rating).
- **Measured on this VM (stub AI, so model time is not in it):** a round
  (assess + reply through the backend) 51–63 ms, feedback 49 ms — these
  bound the non-model overhead only. No reply times can be measured on
  Roni's M1 from this VM; the README's "Running fast on a Mac mini M1"
  section now documents the feedback findings, the caps and how to
  measure on the Mac (time the same round-2 message before and after,
  with a stopwatch).

## Verification (26 Dec 2026)

- Backend 878 passed, ai-service 246 passed, frontend 358 passed;
  ruff check and format clean in all three services.
- Playwright sweep `verification/screenshots_round5.py`: 24 screenshots,
  all checks pass except one script artefact (the "stub AI back up"
  check ran inside the backend's 10 s health cache; verified separately
  — the stub is up and `/health` reports available again).
- The round-4 ZIP (7,527,208 bytes) is the baseline; the round-5 ZIP is
  built with `verification/build_fixed_zip.py` and uploaded as an update
  of the same Drive file (same link), with size and MD5 verified on
  Drive after the upload (recorded in the delivery report, not here:
  the ZIP's own MD5 cannot be written inside itself).

# Agora Mind — Round 4: Roni's 26 Dec 2026 test of the round-3 build (one-to-one, warranty, round 1, speed)

Roni tested the round-3 build himself and replied it is getting closer
but still far from one-to-one, and that some requests feel ignored. Every
point he raised is closed below and verified against his screenshots with
real screenshots of the running app (desktop 1600×900 and 1280×800,
mobile 390×844, under `verification/shots-round4/`).

- The hero now spans the full width between the columns at every
  viewport. Root cause: Streamlit's own `max-width: 100%` on the vertical
  block clamped the hero's `calc(100vw - 180px)` width to the main
  block's content width (1220 px), so above 1420 px viewports the hero
  stopped at 1220 px and left a huge empty cream area on the right —
  exactly his wide screenshot. Fixed with `max-width: none` on the hero
  (and the same breakout for the practice-room workspace and the dialogue
  heading). Verified at 1600×900 (hero 90→1510) and 1280×800. The
  practice room spans the full width the same way, not a narrow centred
  column.
- The "Your negotiations" block is gone from the home page — it is not in
  the reference; negotiations live under My Negotiations. Home is the
  hero plus the practice choice only. The own-scenario cards that block
  rendered (`scenario_card`) are removed with it; the rows under My
  Negotiations are now the only place to open your own negotiations.
- The "Practise" tab is renamed "Home" everywhere (top bar and tests),
  still disabled on the home screen.
- The leave-creation confirmation actually works now. Root cause: it only
  fired after the first answer (the check looked for a log entry) and only
  on the Home tab — "My negotiations" and "How it works" navigated away
  with no dialog. Now any set-up in progress (even before the first
  answer) triggers the dialog on every top-nav tab, with the pending
  destination remembered: "Are you sure you want to leave? Everything
  you created will be deleted." No stays, Yes deletes the draft and goes
  where you asked. Verified with a real browser click mid-creation,
  before the first answer (screenshot `11-1600-leave-dialog.png`).
- "Warranty months" is gone completely. The round-2 seed fix was not
  enough: existing databases kept the term in saved scenarios, tries,
  round messages and feedback. Round 4 adds a data migration
  (`backend/app/db.py: migrate_removed_terms`, run at startup, guarded by
  the `warranty_removed_v1` marker, idempotent): it deletes the item from
  saved scenarios (plus its round offers and agreed values), scrubs the
  term out of stored round messages, removes it from saved set-up drafts
  and saved labels, and scrubs or deletes feedback reviews that mention
  it. The car example is Price-only unless the user adds a term himself.
  A whole-codebase grep leaves only the migration code itself, its tests,
  font licence boilerplate ("WITHOUT WARRANTY OF ANY KIND"), and the
  historical CHANGELOG/HUMAN_FEEL_NOTES entries. Verified with a fresh
  database and with a migrated old-seed database (unit tests) and by
  grepping the live database: the only hit is the migration marker
  itself.
- Round 1 is no longer the model stating the current terms. "Where things
  stand" is the static display that was already there — the
  "ON THE TABLE"/"WHERE THINGS STAND NOW" panel, shown before the user
  writes anything — and the caption now says "Their starting terms are on
  the table" (it used to say "Waiting for their first offer"). The
  model's first real reply comes only after the user's first message and
  must respond to it in substance: the ai-service instructions, the
  round-1 prompt, both fallbacks and the validator all forbid stating or
  quoting the terms in round 1 (for every kind, not just job terms), and
  the reply validator now flags a round-1 message that contains any offer
  number or "my offer is". Verified with a simulated car negotiation:
  round 1 "I hear your point. What change are you proposing?", then
  substantive replies with human-sized concessions.
- "Find a message" / "Hide message index" / "Go to round N" is deleted
  entirely — feature, UI, session state and tests.
- A bust for every counterpart, never initials and never an imageless
  panel: job terms → Franklin (as before), seller/purchase → Cicero,
  freelance → Plato, other → Socrates. All three new photographs are
  verified freely licensed on Wikimedia Commons and credited in
  `frontend/CREDITS.md` (Cicero CC BY-SA 4.0, José Luiz; Plato and
  Socrates CC BY 2.5, Marie-Lan Nguyen/Jastrow). Nothing invented, nothing
  generated. On phones the bust stays visible as a small round thumb
  instead of being hidden. Aristotle above the offer panel is no longer
  cropped to the top of his head: the band is taller and anchored at the
  face (`object-position: center 40%`).
- Model speed on a Mac mini M1: the prime suspect is confirmed by the
  setup — Ollama inside Docker on a Mac has no GPU access (Docker Desktop
  cannot pass the GPU through), so the Model Runner runs CPU-only inside
  a Linux VM, far slower than native Ollama on macOS (Metal). Round 4
  adds a native-Ollama path: `compose.native-ollama.yaml` points the
  ai-service at Ollama running natively on the Mac
  (`host.docker.internal:11434`), used instead of `compose.model.yaml`,
  with `OLLAMA_MODEL` as an env choice (recommended `gemma3:4b`; smaller
  `gemma3:1b` / `qwen2.5:3b` / `llama3.2:3b` are faster per token but
  weaker, and validator retries can wipe out the gain; the 12B
  `ai/gemma3-qat:12B-Q4_K_M` is more human but slower and needs ~16 GB
  unified memory). The README has a new section "Running fast on a Mac
  mini M1" with the recommended setup, the alternatives, and how to
  measure reply time with a stopwatch. Streaming was deliberately NOT
  implemented: the whole reply must pass the output validator before
  anything is shown, so a streamed-then-rejected reply would display
  invalid text (possibly invented numbers), and it would need SSE
  plumbing across frontend → backend → ai-service → Ollama. `num_ctx` /
  `keep_alive` cannot be set through the Ollama client — keep-alive is
  server-side only (`OLLAMA_KEEP_ALIVE=30m ollama serve` keeps the model
  loaded past Ollama's 5-minute idle unload). No reply times were
  measured on his M1 from this VM; the README says so and gives the
  measurement steps instead of invented numbers.
- Still not reproduced: the desktop hero crops Athena's spear hand at the
  panel's right edge (as in round 3; the full statue is visible on the
  phone hero). The practice-room reference shows a microphone in the
  input (not added — no microphone, by decision) and the My Negotiations
  reference shows a search bar (not added — no search, by decision).
  Noticed while verifying: the set-up's example picker shows "Ask for a
  raise" twice (two job-terms examples share those display words) — a
  pre-existing quirk, not changed in this round.
- Tests: backend 878 passed, ai-service 246 passed, frontend 356 passed
  (ruff clean everywhere). The e2e Playwright suite was updated for the
  renames and removals but could not be run in this VM (no Docker for
  the e2e stack); the same flows were verified with the Playwright
  verification script against the stub-AI stack instead.
  Screenshots: `verification/screenshots_round4.py` (18 shots).

# Agora Mind — Round 3: the design identical to Roni's references (26 Dec 2026)

Roni sent 6 new reference images after round 2 and asked for the design
exactly like them, keeping every round-2 fix. Implemented as a purely
visual restyle on top of the round-2 behaviour and verified with real
screenshots of the running app (desktop 1280×800 and mobile 390×844,
under `verification/shots-round3/`).

- Home is the Athena version of the references: black hero, Athena with
  gold helmet, spear and Nike on the right (the same Commons photograph,
  re-cropped with its blue sky keyed to black), "WHAT WOULD YOU TRADE
  FOR MORE?", gold rectangular "Start practising" button and an underlined
  "See how it works" link. On phones the hero stacks with the full statue
  visible.
- Classical columns flank the page on desktop — now photographic, not
  CSS-drawn: single Corinthian columns cropped from a freely licensed
  photograph of the Library of Hadrian, Athens (CC BY-SA 4.0, see
  `frontend/CREDITS.md`; no tall single-column photo of the Vienna
  Parliament exists on Commons). Content clears them (100 px padding at
  1100 px and up), so no card or text paints over the photos. The hero
  spans exactly between them.
- The practice room has three columns on desktop, as in the reference:
  a black counterpart panel on the left, the chat in the centre, the
  offer panel on the right. The panel shows Franklin's bust (Houdon,
  1778, CC0, black background) for job-terms negotiations — the manager
  archetype — with the counterpart's name in serif caps and their role
  and traits below when the scenario has them; any other counterpart
  gets their initials in a gold-ringed circle, never a stranger's face.
  On phones the panel is a slim black strip with the name (the bust is
  desktop-only, like the offer art). Aristotle's bust (Palazzo Altemps,
  public-domain photograph) stands above the offer panel, fading gently
  into the card. The old `agora.webp` art stays on the "Before you
  start" screen.
- My Negotiations matches the reference: cream page, photographic
  columns, serif "My negotiations", filter tabs with counts and a gold
  underline on the active one, rows with status lines, Continue as a
  black rectangle, the other actions as white rectangles, a "…" menu per
  row, and a black "New negotiation" button. No search box: the reference
  shows one, but the standing decision (no search) wins.
- The example cards are in seed order inside each kind, so the first
  three are Ask for a raise, Negotiate a job offer and Buy for a better
  price, as in the reference — the backend lists newest first, which had
  put the newest job-terms example first. The same order is used in the
  set-up's example picker.
- The page background is now the flat warm cream of the references
  (`#F4EEE1`), buttons are rectangular (6 px radius), practice cards
  carry the marble texture, and the counterpart's bubbles are white.
  Nothing else changed: all round-2 behaviour is intact (clickable
  whole cards, 10 examples via "+", Practise = home with the active tab
  disabled, logo not clickable, no username/avatar/theme toggle, no date
  in creation, difficulty only at "Before you start" and shown in Tries,
  home-leave confirmation, no status bar, no warranty-months default,
  chips fill the input instead of sending, human concessions, bottom
  Accept/Walk away, no revealed-line section, no "what to take" card,
  direction-aware floor wording, no search/mic, online-only).
- Fixed along the way: the three difficulty pills on "Before you start"
  ran off the right edge on a 390 px phone (the third was clipped); they
  now wrap. The unused `athena-vienna.webp` was removed from the bundle
  (the hero uses `athena-black.webp`).
- Still not reproduced: the practice-room reference shows a microphone
  in the input (not added — no microphone, by decision) and the My
  Negotiations reference shows a search bar (not added — no search, by
  decision). The reference practice room shows the counterpart's role
  and traits ("Your manager. Friendly, listens to facts."); the app
  shows them only when the scenario has them — the salary example has
  neither, so its panel shows the name alone. The desktop hero crops
  Athena's spear hand at the panel's right edge; the full statue is
  visible on the phone hero.
- New tests: `frontend/tests/test_round3_design.py` (Franklin for job
  terms, initials otherwise, Aristotle above the offer, photographic
  columns). Screenshots: `verification/screenshots_round3.py` (plus
  `shots_round3_mobile_top.py` for the mobile strip).

# Agora Mind — Round 2: Roni's 26 Dec 2026 notes (design, 10 examples, human concessions, faster replies)

Roni's full notes from 26 Dec 2026, implemented and verified against his
sketches with real screenshots of the running app (desktop and mobile,
under `verification/shots-round2/`).

- Design matches Sketch 1: the Athena hero image actually shows (root cause
  was file permissions — the image and the how-it-works video were mode 0660
  and the container runs as `appuser`, so they failed to load; fixed with
  `chmod 644` plus a `chmod -R a+rX` guard in the Dockerfiles so it cannot
  happen again). The top bar is the sketches' plain serif "AGORA MIND"
  wordmark — not clickable — with Home / My negotiations / How it works; the
  tab of the screen you are on is disabled; the username, avatar icon and
  light/dark toggle are gone.
- Practice cards are whole-card clickable. The "+" card reveals all ten
  built-in examples (3 before, 10 now: salary, used car, freelance quote,
  rent, tutoring rate, phone plan, selling a laptop, car insurance, job
  offer, gym membership), and only then a "Create your own" card. The same
  expansion works in the set-up's example picker. "Warranty months" is gone
  from the used-car example — a user can add it as a custom term.
- "See how it works" never shows a traceback any more: the video is read as
  bytes first, and an unreadable file falls back to the screenshot
  slideshow. The video itself was re-recorded for this round and its first
  2.5 s (a blank loading frame) trimmed, so it now opens on the home hero
  with Athena instead of a white frame (33.5 s, 1,264,190 bytes).
- No date anywhere in scenario creation (no reminder agent yet): no date
  question, no date in the review card, the edit dialog or the lists.
- The set-up questions are reworded: "Who are you negotiating with?" with
  their role, and the walk-away question is direction-aware — a buyer is
  asked for the highest price they'd still pay, a seller for the lowest
  they'd still accept. Floor/target labels, bar legends and the track use
  the same direction logic ("floor" when more is better, "ceiling" when
  less is better).
- Difficulty is chosen only on "Before you start", right before the
  conversation — never at scenario creation. A negotiation with no tries
  takes the difficulty as its own; one with tries keeps its own, so a
  different level starts a copy of it (the backend locks difficulty once
  tries exist). Every try shows its difficulty, rounds used and outcome in
  the tries list.
- Home pressed mid-creation asks first: "Are you sure you want to leave?
  Everything you created will be deleted." No stays, Yes deletes the draft
  and goes home.
- The status bar is gone everywhere: the post-write notice banner is not
  rendered any more, and the "That's N rounds" line is plain text.
- Suggestion chips fill the chat input instead of sending, so the text can
  be edited or sent as-is.
- The counterpart no longer moves in mechanical equal steps: a STRONG
  argument earns two steps, FAIR one, WEAK none, and each item's ladder uses
  uneven per-item weights, so moves vary. The limit is still reached exactly
  at the last step.
- Accept / Walk away also appear at the bottom of the practice room after
  the last round, with the same behaviour as the top bar. The bottom row's
  Accept button no longer slides under the fixed decorative column at the
  page edge: the main block now paints above the columns (`position:
  relative; z-index: 1`), verified with a real screenshot at 1280×800.
- "REVEALED: WHERE THEIR LINE WAS" and "What to take into your next
  conversation" are deleted from the outcome screen.
- Replies are faster: the ai-service now starts the topic check in parallel
  with the reply generation instead of running it after, removing one
  sequential local model generation from every round. `/assess` → `/reply`
  cannot be parallelised (the reaction depends on the assessment); local
  inference time still dominates.

# Agora Mind — Notes redo: green bar, top bar, hero, rounds by difficulty, How-it-works video (25 Dec 2026)

The 12 notes from Roni's marked-up screenshots, implemented and verified
against the sketches with real screenshots of the running app (desktop and
mobile, under `verification/shots/`).

- The green status bar is gone everywhere: notices are now neutral text
  (gold left border, paper background), and no `st.success` remains in the
  app.
- There is no sidebar any more: the dark/light toggle and the profile live
  in the top bar, on every screen. The logo is a button that goes home from
  every screen; "Practise" goes home; "How it works" works from every
  screen (a real screen now, `how=1`, not a walkthrough).
- The Athena hero is fixed: the image was served but rendered at height 0
  because Streamlit's element wrapper collapsed its `height: 100%`; the
  wrapper is now `position: static` for the hero. The hero shows Athena in
  the black panel with readable text, on desktop and on mobile.
- "How it works" plays a real 34-second video of the app being used
  (`frontend/static/how-it-works.mp4`, 1280×800, h264, 1.2 MB): pick the
  salary example, review it, create it, send two messages, accept the
  offer, see the outcome. Recorded from the running app with Playwright +
  ffmpeg (`verification/record_video.py`). If the video file is missing, an
  animated slideshow of real screenshots (`frontend/static/how-it-works/`)
  plays instead.
- Difficulty now sets the number of rounds: Easy 3, Medium 5, Hard 10.
  `max_rounds` comes from the scenario's difficulty everywhere (backend,
  frontend "Round X of N", the set-up's difficulty picker in the review
  card, the How-it-works steps); `MAX_ROUNDS = 10` is only the absolute
  cap. The 409 when a try is full names the difficulty's limit.
- "Walk away" is hidden until at least one round exists.
- Reply and assess now handle any input: typos, very long, very short,
  non-English, repeated, hostile, emoji, weird characters, numbers only.
  An unratable message is `WEAK`, never `invalid`; a reply validation
  failure retries, then falls back to a safe in-character reply stating
  exactly the computed offers — never a 502, no blocked rounds. (The
  ai-service itself answers 502 to its own caller on validation failure;
  the backend turns it into the fallback. Genuinely unrelated requests,
  like "Write a recipe", are still refused with 422.) Battery-tested
  through the ai-service endpoints and through real backend rounds; see
  `ai-service/tests/test_any_input.py` and `backend/tests/test_any_input.py`.
- Info diet: "Your progress" and "Your best result so far" are gone, the
  "Terms at a glance" table no longer shows "Their best possible offer",
  the hero's "Your next conversation" card is gone, and the Overview no
  longer has a header card or a "Next up" card.
- Setup: the Overview's "What do you want to practise?" shows the three
  example cards plus a "+" card, and the set-up's first step shows the
  same three examples plus "+". Picking an example pre-fills and shows the
  review card; "+" starts the custom flow.
- Mobile top bar: the three tabs now share one row instead of stacking,
  with the logo above and the toggle and profile below.
- The `httpx` proxy bug is fixed: `trust_env=False` in the backend's AI
  client and in the frontend's `_request`, so bracketed IPv6 `NO_PROXY`
  entries no longer break calls with `InvalidURL: Invalid port: ':1]'`.

# Agora Mind — Sketch 1 design + Pages notes, dark-mode contrast audit (25 Dec 2026)

## 0. Sketch 1: Athena hero, top navigation, My negotiations

The Overview now follows Sketch 1: a black hero panel with Athena (gold
helmet and spear, the Vienna Parliament statue) under "WHAT WOULD YOU
TRADE FOR MORE?", a gold "Start practising" button, classical columns
flanking the page on desktop (CSS only), and the three example negotiations
as marble cards. The sidebar is no longer the navigation: the top bar is
Practise / My negotiations / How it works, and the sidebar keeps only the
profile, the dark/light appearance toggle and the analytics note. A fresh
launch still always opens on the Overview.

New screen **My negotiations** (`negotiations=1`): tabs All / In progress /
Not started / Finished with counts, one row per negotiation with title,
counterpart (+role), a status line ("Round 3 of 10 · Offer 18,380, goal
21,000" / "Not started · Meeting on 3 January" / "Finished: deal · Agreed
on 4 December") and a per-row action (Continue / Start / See review), plus
a "New negotiation" button. Its data comes from the overview payload plus
each scenario's tries; no new backend endpoint, and no search box or
microphone (both are out of scope).

Set-up: the first step offers the three example negotiations as tappable
buttons ("Ask for a raise", "Buy for a better price", "Quote a client")
plus "Something else", instead of free text first. Choosing one pre-fills
the whole set-up and shows it as a review card to edit, and only then is
anything created (the example's difficulty, context and arguments are
carried over; nothing is created by choosing).

Removed from the room and Overview: "The other side" panel, the
preparation checklist ("N of 4 ready") and Practice level. Editing a
negotiation that already has tries no longer mutates it: the Edit button
opens "Start a new negotiation from this one", which copies it at the
same difficulty with no tries (`POST /scenarios/{id}/copy`) and opens the
copy for editing; the original and its tries are never changed.

Images: the Athena photograph is verified on Wikimedia Commons (Jorge
Royan, 2007, CC BY-SA 3.0) and bundled locally at
`frontend/static/images/athena-vienna.webp` (83 KB); see
`frontend/CREDITS.md` for the source, licence and crop, the CSS-only
columns, the fonts, and the non-commercial educational note (including
the Aristotle Italian-museum caveat — no such image is used). The
model-unavailable notice is reworded with no technical words ("Something
went wrong, so live practice is paused for now…"); backend detail strings
stay technical. Covered by `frontend/tests/test_sketch1.py`,
`frontend/tests/test_contrast.py` and updates in `test_app.py`,
`test_ai_unavailable.py`, `test_reply_source.py`, `test_walkthrough.py`
and `test_fresh_launch.py`.

## 0b. Dark-mode contrast audit: the invisible connection-error text

Roni once saw a connection-error state in dark mode where the text was
also dark, so it was invisible. The audit found the native Streamlit
"Connection error" dialog is a `[data-testid="stDialog"]` dialog, which
the app's dark mode already styles with a dark background and light text
— that dialog itself was not reproducible in-process (it only appears
when the websocket drops, which AppTest never does). Two real dark-mode
failures were found in the app's own styles and fixed:

- the walkthrough tour-progress badges: white text on `--clay`, which the
  dark transform turns into light lavender (`#BFACFF`, ~1.9:1) — now
  pinned to dark fills in `DARK_WIDGETS`;
- the "On the table" number: gold-dark (`#8A6D1B`, 2.8:1 on the dark
  track card) — now light gold (`#E8C18B`) in dark mode.

The hero's text colours were also chosen outside `DARK_COLORS`, so the
dark transform cannot turn them dark-on-dark, and the connection-error
dialog got an explicit dark background + light text rule. Every audited
pair now passes WCAG AA (≥ 4.5:1) in both themes, pinned by
`frontend/tests/test_contrast.py`, which reads the real stylesheet and
dark-mode overrides and recomputes the ratios.

# Agora Mind — model-bridge config fix + socratic-mind rename (25 Dec 2026)

## 0. A fresh launch always opens on the Overview

The open screen lived in `st.query_params`, so a reload or a restart could
land the user deep inside a previous screen (room, practice chat, outcome).
Now the first run of a new browser session clears the navigation params
(`scenario`, `attempt`, `view`, `new`) and opens on the Overview; only the
theme survives the reset. In-session navigation is unchanged: once launched,
`open_screen` keeps the URL, and reruns leave it alone. Covered by
`frontend/tests/test_fresh_launch.py` (7 tests: deep URLs for room, tries,
attempt, read-only chat and set-up all land on the Overview; the theme is
kept; in-session navigation still works). `tests/conftest.py:run_app` marks
its session as already launched, so existing deep-link tests keep driving
in-session navigation.

## 1. `docker compose up` failed on the model overlay

`docker compose -f compose.yaml -f compose.model.yaml up --build -d` failed
with: `cannot create config "socratic-mind_model-route" in read-only service
model-bridge: 'file' is the sole supported option`. Root cause: the
`model-bridge` service in `compose.model.yaml` is `read_only: true`, and its
`configs:` entry used an inline `content:` Caddyfile. Docker Compose does not
allow inline-content configs in a read-only service — only file-based ones.

Fix (`compose.model.yaml`, new file `model-bridge.Caddyfile`): the Caddyfile
moved verbatim into `model-bridge.Caddyfile` at the repo root, and the config
is now `file: ./model-bridge.Caddyfile`. The service stays `read_only: true`
with `cap_drop: [ALL]` and `no-new-privileges` — nothing was loosened. No
other service in `compose.yaml`, `compose.e2e.yaml` or `deploy/compose.*.yaml`
has a `read_only` + inline-config combination (checked).

## 2. Renamed `socratic-mind` → `agora-mind` everywhere

Every live occurrence of the old name is gone: the Compose project
(`name: agora-mind` in `compose.yaml`), `socratic-e2e` → `agora-e2e`, the
`socratic-final` tag reference → `agora-final`, and all mentions in code,
docs, README, AGENTS.md, CLAUDE.md, scripts, CI agent configs and comments.
The only remaining mentions of `socratic-mind` are deliberate notes about the
old name, in the migration notice below.

**Data-migration caveat — read before the first start with the new name:**
renaming the Compose project changes the prefixed volume name, so an existing
installation's old `socratic-mind_backend-data` volume is **not** picked up
automatically — the app would start with an empty database (the three
examples). To keep your negotiations, copy the volume once (see README):
`docker volume create agora-mind_backend-data` then copy with an alpine
one-liner from `socratic-mind_backend-data` to `agora-mind_backend-data`.
The `agora-final` tag does not exist in GitHub yet — the docs now point at
it, so create it from the same commit as `socratic-final` if the link should
work (`git tag agora-final socratic-final && git push origin agora-final`).

# Agora Mind — online-only: no model, no practice (25 Dec 2026)

Roni's decision: the app is online-only. The default stack ran offline
deterministic models when `AI_MODEL` was unset, so a negotiation could be
"played" against scripted words. Now live practice needs a real local model
(`docker compose -f compose.yaml -f compose.model.yaml up --build -d`). When
the model is unavailable the app must not silently fall back: it says so
plainly and only reads work.

## What changed

- `ai-service/app/offline.py` — **deleted**. There is no offline model any
  more. `/reply`, `/assess` and `/feedback` answer 503 `{"detail": "AI model
  is not configured"}` when no model is configured; `/health` keeps working
  and reports `{"status": "ok", "model": <name or null>, "model_configured":
  bool}`. The generic-substance assessor work survives where it belongs: the
  real-model prompt in `ai-service/app/assess_agent.py` still judges
  substance generically ("Judge substance, not phrasing", "by SPECIFICITY,
  not by length", cross-domain examples), and the assess eval set grew to 37
  cases in `ai-service/evals/assess_cases.yaml` (the offline assessor's unit
  cases moved there; they can only be scored against a real model now). The
  offline prototype logic survives only at `/tmp/proto_assess.py`, outside
  the tree, and is not restored.
- `backend/app/ai_client.py` — `reply()` and `assess()` raise 503 `"AI
  service unavailable"` when `AI_SERVICE_URL` is empty (no more `None` /
  `"unavailable"` returns). `feedback()` already did.
- `backend/app/counterpart.py` — `scripted_message` and its templates are
  gone. The offer ladder (`scripted_offer` / `counterpart_offer`, `climbed`,
  `decide_move`, `move_roll`) stays: it is the backend's rule, not a reply
  fallback. `ReplySource.scripted` and `Assessment.unavailable` stay as
  values for old database rows only.
- `backend/app/routers/attempts.py` — rounds and forks take their words only
  from the AI service; a failed or missing AI service is a 503 and nothing
  is written.
- `backend/app/main.py` — `/health` now reports the AI service too:
  `{"status": "ok", "ai_service": {"available": bool, "model": str | null,
  "reason": "ok" | "not_configured" | "unreachable" |
  "model_not_configured"}}`, probed live (cached 10 s).
- `frontend/api.py` — `health()` returns the body; new `ai_available()`
  helper; new `AI_UNAVAILABLE_NOTICE` (exact wording below).
- `frontend/streamlit_app.py` — while the model is unavailable the notice
  shows at the top of every screen and starting a try, sending a round,
  forking and asking for feedback are disabled. Reads, closing a try,
  scenarios, arguments and existing feedback stay available. Creating a
  scenario stays available (plain data entry) but starts no try. The
  "The AI counterpart plays them this way when it's online." caption is now
  "The AI counterpart plays them this way." — online is the only mode. The
  old scripted-reply caption stays for old rounds with
  `reply_source == "scripted"`, and the built-in-coach caption stays for old
  feedback with `model == "offline"`.
- Tests: the backend and ai-service suites now use fake AI clients (backend
  `tests/conftest.py` installs a default fake; ai-service tests use
  `TestModel`/`FunctionModel` overrides). Tests that pinned the scripted
  path were re-scoped honestly — the removed behaviour's tests were deleted
  (`backend/tests/test_counterpart.py` wording tests, ai-service offline
  behaviour tests in `test_reply.py`, `test_assess.py`, `test_feedback.py`,
  `test_practice_quality.py`) and the eval harness is covered by stub models
  in `ai-service/tests/test_evals.py` instead of an offline baseline.
- Compose/CI/scripts: the default run is `docker compose -f compose.yaml
  -f compose.model.yaml up --build -d`; `compose.e2e.yaml` no longer forces
  `AI_MODEL: ""`; `scripts/verify.sh`, `scripts/smoke-round.sh` and
  `scripts/check-recovery.sh` add the model overlay; `deploy/compose.prod.yaml`
  sets `AI_MODEL: ""` (empty = not configured; the demo is read-only without
  `DEMO_LOCAL_MODEL=1`); CI's eval step is now a refusal check (exit 2) and
  its compose/browser jobs add the model overlay.
- Docs: `README.md`, `AGENTS.md`, `CLAUDE.md`, `ai-service/README.md`,
  `.env.example`, `docs/analytics.md` updated for the online-only run and
  the read-only mode. `docs/ex3-work-orders.md`,
  `docs/earned-concessions-work-orders.md` and `docs/release.md` are
  historical records and were left as they are.

## Exact user-facing wording

- The notice, at the top of every screen while the model is unavailable:
  "Live practice is paused — the AI counterpart is unavailable. The AI model
  that plays the counterpart isn't running, so no new practice can start
  right now. Your negotiations, past tries, outcomes and saved feedback are
  still here to read. To practise again, start the model with `docker compose
  -f compose.yaml -f compose.model.yaml up --build -d`, then reload this
  page."
- A round that can't reach the AI service: "The AI counterpart is
  unavailable, so your message was not sent. Try again in a minute."
- A fork: "The AI counterpart is unavailable, so the new try was not
  created. Try again in a minute."
- Feedback: "AI service is unavailable, try again in a minute."

## Read-only mode (no model)

Viewing works: the scenario list and room, attempts and their full
history/rounds, outcomes, and existing feedback. Closing a try (Walk away /
Accept) works. Creating or editing a scenario and its arguments works — it
is plain data entry with no AI involvement, so a scenario can be prepared
while the model is down and practised when it is back. What never works
without the model: creating an attempt, sending a round, forking, and
generating feedback (each is a 503 and writes nothing).

## Verification (25 Dec 2026)

Tests: backend 829 passed, ai-service 198 passed, frontend 316 passed;
ruff clean in all three services. Evals refuse without a model (exit 2:
"Evals need a real model: set AI_MODEL ... There is no offline baseline any
more, so nothing is scored."). Live end-to-end (no docker on this machine):
(a) with no AI service running, a round/fork/feedback is 503 "AI service
unavailable" and writes nothing, while reads, close and outcome work;
(b) with a stub AI service (a tiny local HTTP server implementing
/reply, /assess, /feedback) a normal round works end-to-end (201,
reply_source "ai"). Docker-based verification (compose up with the model
overlay, browser/e2e tests, Docker Model Runner on GitHub runners) could not
be run here; CI must confirm it. `frontend/e2e/test_e2e.py` still references
the offline coach/assessor in places; its expectations were flagged, not
rewritten, since they need the docker stack to verify.

# Agora Mind — stuck-boss fix: concrete evidence moves the counterpart (25 Dec 2026)

Roni's bug report: in a salary negotiation (15,000 → 22,000, remote days
0 → 2, MEDIUM, Tom) rounds 4, 5 and 6 held no matter what he said — extra
hours worked for free and bugs fixed outside his responsibility, more
projects than a regular employee, modules that made the company more
efficient and let it hire fewer people. Root cause, both on our side:

- The offline assessor had no cue for delivered results: round 4 rated
  `FAIR`/`VALUE`, rounds 5 and 6 `WEAK`/`NONE`. The real-model prompt had
  the same gap.
- Even a recognised point usually lost the roll: `STRONG` moved only 0.7 on
  MEDIUM and 0.35 on HARD, `FAIR` only 0.2 on MEDIUM.

## Changes

- `ai-service/app/offline.py` — new `_DELIVERED` cue (fixed bugs, shipped
  modules/features, work that made the team more efficient or let it hire
  fewer people, more projects/work than peers, unpaid extra hours, saved
  money/time) rates `EVIDENCE` and `STRONG`; `_SPECIFIC_FACT` gained "for
  free", "unpaid", "not my responsibility/job", "outside my
  responsibility/role/job", "more efficient", "fewer/less employees".
  Topic-agnostic. Vague, pressuring, bare-number and repeated messages
  still hold, and a repeated delivered result is `WEAK`.
- `ai-service/app/assess_agent.py` — the real-model instructions now list
  delivered results as evidence and say to judge substance, not phrasing:
  short wording and spelling mistakes do not weaken a concrete fact.
- `backend/app/counterpart.py` — `MOVE_CHANCE` for `STRONG`: EASY 1.0,
  MEDIUM 1.0 (was 0.7), HARD 0.8 (was 0.35). `FAIR`/`WEAK` unchanged. One
  concession step per round unchanged.
- Tests that pinned the old chances updated to the new table
  (`backend/tests/test_counterpart.py`, `backend/tests/
  test_earned_concessions.py`); Roni's exact messages are now regression
  cases in `ai-service/tests/test_assess.py` and eval cases in
  `ai-service/evals/assess_cases.yaml` (11 → 14 cases); eval-count tests in
  `ai-service/tests/test_evals.py` updated.
- Docs: `AGENTS.md`, `CLAUDE.md`, `README.md` (move-chance table, the
  `STRONG` definition, test counts 951/268/301, assess eval 14 cases with a
  2026-12-25 results row), `docs/earned-concessions-work-orders.md` (D1,
  the average-steps paragraph, EC-1/EC-2 expectations, plus a fix note at
  the end).

## Verification (25 Dec 2026, live backend over real HTTP, offline path)

Replaying Roni's exact 6-round transcript before the fix: round 2 `FAIR`
held, round 4 `FAIR` (moved only by a lucky roll in this replay; held in
his run), rounds 5 and 6 `WEAK` held. After the fix: rounds 4, 5 and 6
rate `STRONG`/`EVIDENCE` and move (15,980 → 16,970 → 17,950, remote days
0.5 → 1). Answering the boss's "How do the extra hours show up in the work
you deliver?" with concrete results moves, and a non-salary FREELANCE
scenario with delivered results moves too. Tests: backend 951 passed,
ai-service 268 passed, frontend 301 passed; ruff clean; evals: reply all
1.00, assess 14/14 all 1.00, feedback 1.00 / 0.95 / 1.00 (the 0.95 is the
pre-existing TacticAccuracy baseline). The real Gemma model could not be
run here (no local model runner on this machine), so the real-model path
is verified by its prompt wording only.

# Agora Mind — README update (25 Dec 2026)

- `README.md` — updated to the current state after the two fix rounds:
  "Continue practice" now lists the saved tries first (round, latest offer,
  counterpart's last reply) instead of reopening one try blindly; the
  negotiation model is stated as it now works (round 1 states where things
  stand, never an offer; exactly one concession step; `STRONG` needs a
  specific, new, relevant reason; a repeat is never `STRONG`); new sections
  "How the counterpart talks" (persona, questions back, topic-agnostic) and
  "Design — 'Across the table'" (palette, type, WCAG AA); test counts
  updated to 25 Dec 2026 (backend 950, ai-service 262, frontend 301) and
  the reply eval set to 13 cases with a 2026-12-25 results row; the larger
  free local model option (`AI_MODEL: ollama:ai/gemma3-qat:12B-Q4_K_M`)
  documented in "Run a conversational model locally"; one honest-limits
  bullet added to "Known limitations". No code changed in this round.

# Agora Mind — human-feel round + UI redesign (25 Dec 2026)

Roni's complaint: the boss still feels generic/bot-like, and the UI feels
like a generic/AI-made chatbot template. This round makes the counterpart
as human as possible for free (no paid APIs, no cloud LLM), generalises
everything to ANY negotiation topic (not only salary), and redesigns the
UI around one idea — a negotiation is two people across a table in a warm
room. No negotiation rule changed: one concession step max, STRONG needs a
specific fact, the status quo is never offered as an offer, hold firm by
default, never promise a future move.

## 1. The boss, more human — all three reply paths

- `ai-service/app/reply_agent.py` — both prompt paths rewritten as a
  persona, not a rule list: first person, varied openings and sentence
  lengths, partial agreement before pushback, questions back, references
  to earlier rounds, tone by round (early = open/curious, late =
  firmer/closing). Few-shot GOOD/BAD examples of human vs generic
  replies. All examples are topic-agnostic (a number, a date, a result,
  a trade offered, something about their situation) — no more
  salary-only examples. Deferral is phrased as consideration ("Let me
  sit with that one — what else matters to you?"), never a promised
  future move.
- `ai-service/app/offline.py` — new follow-up pools: `_REACTION_FOLLOW_UPS`
  (MOVED acknowledges and looks ahead; HEARD partly agrees and asks for
  more; HELD asks a genuine question with no budget line) and
  `_LATE_ROUND_FOLLOW_UPS` (rounds 8–10, closer to a close). New generic
  echo mechanism (`_echo_lines`): follow-ups built around a content word
  — or a compound ("support window", "release checks") — the user
  actually used. Specifics are echoed in words, never numbers (the
  numbers validator forbids numbers not in the offer). The three
  near-identical tenure lines were reworded so different points read
  differently. Pinned strings untouched: round-1 exact text, reaction
  openings, `_PRIORITIES`, leave/market/coverage branches.
- `ai-service/app/rules.py` — anti-repetition expanded: a new
  sentence-level check (`repeated_sentence`, 0.96, last 3 rounds, offer
  framing exempt) and the whole-reply check now compares follow-ups
  only (`_follow_up` / `_same_follow_up` at 0.95), because the reaction
  opening is framing shared by design, like the offer quote. This fixed
  a real bug: two different tenure points ("I led …" then "I saved …")
  used to end in 502 "AI returned invalid output" on every retry.
- `ai-service/app/assess_agent.py` — one added sentence: the evidence
  examples apply to any topic (price, deadlines, scope, terms), not only
  salary. Rating logic unchanged.
- `backend/app/counterpart.py` — CONCEDING 3 → 7 lines, HOLDING 2 → 6,
  all varied, human and topic-agnostic (partial agreement, genuine
  questions). `_pick` now hashes the offers AND the user's message, so
  wording varies with what the user said too; still deterministic.
  MOVED_REPLY / HEARD_REPLY / HELD_REPLY / OPENING / FINAL unchanged.
- `ai-service/evals/reply_cases.yaml` — two new non-salary cases:
  `vendor_deadline_scope` and `purchase_warranty_comparison`.
- `ai-service/tests/test_evals.py` — the dataset-size guard went from
  8–12 to 8–14 cases (renamed `test_each_dataset_has_8_to_14_cases`),
  because the reply set intentionally grew to 13. The only test touched
  in this round.
- `HUMAN_FEEL_NOTES.md` (new) — both live transcripts, before/after
  boss replies, and an honest "what still feels generic and why" section.

## 2. UI redesign — "Across the table"

- `frontend/.streamlit/config.toml` — `headingFont` is now Source Serif 4
  (bundled woff2, still offline-safe). Everything else in the theme
  unchanged.
- `frontend/static/agora.css` (644 → 716 lines) — walnut `#7A4A21` table
  edge on the offers track, "revealed" card, hero and banners; gold
  top rules on offer-term cards; the decision bar is now its own card
  under the offers; 2px avatar rings (petrol = you, terracotta =
  counterpart); serif hero/wordmark; one card language everywhere
  (20–22px radius, single shadow); previously unstyled containers now
  styled (`setup-tip`, `setup-editor`, `quote-draft-suggestion`,
  `coach-observations`, `label-goal`, `label-revealed`, `nav-draft`,
  `track-details`); sidebar open entry gets a terracotta inset bar;
  ≤630px the decision bar wraps instead of clipping.
- `frontend/streamlit_app.py` — one line: `"#7A4A21": "#C89D70"` added
  to `DARK_COLORS` so walnut maps in dark mode. No logic, labels, keys
  or flows touched.
- Note: `AGENTS.md` still says "CSS is one static string in
  `streamlit_app.py`" — that no longer matches the code (the sheet is
  `static/agora.css`, loaded via `st.html(api.STYLESHEET)`); the
  `AGENTS.md` line is the stale part, not the code.
- Full design rationale (palette with hex values and contrast ratios,
  typography, spacing system, screen-by-screen changes) is in the
  redesign notes; the palette is warm plaster cream `#F8F5EF`,
  terracotta `#AD3B0D`, petrol `#064756`, walnut `#7A4A21`, gold
  `#E8C18B` — all text pairs pass WCAG AA (computed, not eyeballed).

## 3. Larger free local model (documentation only — default unchanged)

`compose.model.yaml` still defaults to `AI_MODEL:
ollama:ai/gemma3-qat:4B`. For a noticeably more human boss on a machine
that can hold it, the verified larger drop-in option is
`AI_MODEL: ollama:ai/gemma3-qat:12B-Q4_K_M` — Gemma 3 12B QAT, ~9.3 GiB
VRAM, ~6.9 GB download; pull with
`docker model pull ai/gemma3-qat:12B-Q4_K_M`. Needs ~10 GiB VRAM (or
16 GB unified memory on Apple Silicon); keep the 4B default on smaller
machines. Alternative: `ai/gemma3:12B` (~8 GB). No live run against the
12B model was done here (no Ollama model is installed on this machine).

## Verification (25 Dec 2026, offline deterministic models)

- Backend: **950 passed**. AI-service: **262 passed**. Frontend:
  **301 passed**. Ruff clean in backend, ai-service and frontend.
  Evals `reply` / `assess` / `feedback` all `--check` Gate OK
  (reply: 13 cases, all 1.00).
- Live end-to-end (ai-service offline + backend over real HTTP):
  (a) Roni's salary scenario (Tom, 15,000 → 22,000, remote 0 → 2 days,
  MEDIUM, 8 rounds) — a STRONG market comparison earns exactly one step
  (15,000 → 16,280), a trade earns another, closed DEAL at 18,850 / 1
  remote day; (b) a used-car purchase (Price 61,000, Warranty months 1,
  MEDIUM, 8 rounds) — the warranty comparison and the trade each earn
  one step, held rounds ask genuine questions, round 8 closes with a
  late-round line. No 502s in either run. Full transcripts in
  HUMAN_FEEL_NOTES.md.
- Note: no Ollama model is installed on this machine, so live runs used
  the deterministic offline models; the real-model prompt changes were
  verified through unit tests and evals only. No live browser is
  available here, so the redesign was verified via the in-process test
  suite (AppTest renders every screen), ruff, HTTP 200 and contrast
  computation — a real-browser visual pass (desktop + ≤630px, plus dark
  mode) is still worth doing before release.

# Agora Mind — fixes (25 Dec 2026)

Release-quality pass on Roni's bug report: the boss (Tom) must feel human,
never present the status quo as an offer, concede only for real reasons and
in small steps, and "Continue practice" must never resume blindly.

## 1. The boss never offers the status quo

- `ai-service/app/offline.py` — round 1 now says "This is where we are now:
  Salary 15,000, Remote days 0 days." instead of "My starting offer is ...".
  The reply instructions (both the offline and the real-model paths) now say
  the round-1 offer is what the user already has, and never invent a budget,
  policy or performance problem the scenario does not state.
- `backend/app/counterpart.py` — the OPENING line is reworded to "My starting
  point is where you are now…"; HOLDING templates are honest ("My offer
  stays at …"); scripted wording is now chosen by the reaction (MOVED /
  HEARD / HELD), not by the round number, so round 2 can hold and round 7
  can concede.
- `frontend/streamlit_app.py` — the round-1 panel says "Where things stand
  now" (was "Their latest offer"), the "Outside your acceptable range" badge
  and the "Some terms fall short…" warning are suppressed until an item
  actually moves, Accept is disabled while the table still holds the start
  values, and the round-1 chip reads "Current terms".

## 2. Concessions are earned, one small step at a time

- `backend/app/routers/attempts.py` — at most **one** concession step per
  climbing round. The old rule gave STRONG arguments two steps, and a second
  consecutive STRONG on MEDIUM forced another move (`second_strong`); both
  are deleted. `HISTORY_TURNS` 4 → 9, so the boss remembers the case past
  round 6.
- `backend/app/models.py` — the `concession_steps` cap is `le=1` (was `le=2`).
- `ai-service/app/offline.py` — the offline assessor now needs a **specific
  fact** (a number, a date, or a concrete fact) for STRONG; word count alone
  never suffices (the old 12-word threshold is gone). Tenure, overtime,
  missions and reviews have their own rubric branches, and a paraphrased
  repeat of an earlier point is caught by near-repeat detection.
- `backend/app/routers/attempts.py`, `ai-service/app/offline.py` — the boss
  answers what the user actually said: the reply must name the specific
  point (years of service, extra hours, missions, reviews) instead of a
  generic budget line. See also §5 for the validator fix this needed.
- `AGENTS.md`, `README.md`, `docs/earned-concessions-work-orders.md` —
  updated to the one-step rule and the specificity rule (EC-2, EC-5, EC-6).

## 3. "Continue practice" shows the saved sessions first

- `frontend/streamlit_app.py` — the resume dialog rows now show the start
  date, "Round R of 10", the latest offer values and the counterpart's last
  reply, plus a "See all tries" link. The Overview button reads
  "Continue practice · {title} · round {R}". The "Before you start" intro is
  skipped when the attempt already has rounds.
- `backend/app/routers/attempts.py` — the latest active attempt is the one
  with the most rounds played (tie-break: highest id), not just the highest
  id.
- `frontend/streamlit_app.py` — fixed a real bug: dialog buttons could never
  fire when the dialog was called inside `if st.button(...)`; the dialog is
  now gated on a `resume_open_{sid}` session-state flag.

## 4. Other bugs found on the end-to-end pass

- `backend/app/routers/attempts.py` (scenario delete) — deleting a scenario
  with its attempts left `attempt_feedback` rows behind and hit the enforced
  foreign key (500). Feedback rows are now deleted too; regression test
  added.
- `backend/app/routers/attempts.py` (fork) — forking re-checked the parent
  after the AI calls and demanded it still be literally ACTIVE; forking a
  closed parent now works when its status is unchanged.
- `backend/app/routers/attempts.py` — SQLite now uses WAL with a 5 s
  busy timeout, so concurrent writes do not fail with "database is locked".
- `frontend/streamlit_app.py` — the practice-strip "sliders" were display
  bars with a dot that read like a handle; the `bar-fill` span is removed.
  A failed draft save is now a visible `st.error` (was a grey caption).
  `_error_for` now preserves a non-list 422 detail string instead of
  swallowing it.
- `frontend/streamlit_app.py` (mobile CSS) — hero copy is full width at
  ≤630 px, the practice-pass right padding is 1.2 rem on mobile, and the
  decision buttons sit next to the input on mobile.
- Deliberately kept: the `SCRIPTED_REPLY` stamp under offline messages,
  because `frontend/tests/test_reply_source.py` pins it.

## 5. Reply-validator fix found by the live end-to-end test

A tenure-flavoured message that got a HELD reply used to end in
`502 "AI service returned invalid output"` on every retry, blocking the
round entirely — the deterministic offline model cannot reword, so a
validator rejection is permanent for that round. Fixed in:

- `ai-service/app/offline.py` (`follow_up`) — the tenure follow-up pool
  grew from 5 to 18 lines (extra hours, years, missions, reviews, hard
  work, led, saved, delivered, on-call, overtime, tenure, track record),
  phrased in the user's own words ("What have you saved …", not "What did
  you save …" — the stemmer is plural-only, so tense matters). Selection
  is anchor-aware: the line must share a content word with *this* message
  (a missions line does not answer a message about extra hours), and it
  never repeats a follow-up already used in the conversation — the pool is
  larger than a 10-round conversation can use.
- `ai-service/app/rules.py` (`reply_problems`) — the near-repeat check now
  compares the spoken follow-up only: the binding offer quote is stripped
  first, so held rounds that legitimately restate the same terms are not
  flagged as repeats. The tenure anchor check is exempt for final rounds
  (a closing line cannot name a point) and is satisfied when the reply
  itself names a tenure point ("led", "missions", …), because anchors are
  at least 4 letters and "led" can never be one.

## Verification (25 Dec 2026, offline deterministic models)

- Backend: **942 passed** (`uv run pytest -q`). AI-service: **262 passed**.
  Frontend: **301 passed**. Ruff clean in backend and ai-service. Evals
  `reply` / `assess` / `feedback` all `--check` Gate OK.
- Live end-to-end (ai-service offline + backend over real HTTP, Roni's exact
  scenario — Tom, salary 15,000 → target 22,000, remote 0 → 2 days,
  MEDIUM, 8 rounds): round 1 names the status quo; a weak message holds;
  the tenure argument (2 years, missions on time, extra hours) earns
  exactly one step (15,000 → ~16,000, not the target); a paraphrased
  repeat is FAIR, not STRONG; a real trade earns one more step; resume
  lists the attempt with 8 rounds and the next round number; closing DEAL
  and reading the outcome work. The Streamlit frontend serves HTTP 200.
- Note: no Ollama model is installed on this machine, so the live run used
  the deterministic offline models; real-model (Ollama/Gemma) behaviour was
  verified through the offline evals and the unit tests only. The repo's
  theme is the light cream/terracotta design; the dark theme in Roni's
  screenshots is not in this repo — redeploy this code to see the fixes.
