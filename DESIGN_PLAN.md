# Agora Mind — REDO round: implementation plan

Written 25 Dec 2026, after Roni rejected the previous Sketch 1 round.
Read first, plan, implement faithfully, verify with real screenshots.
Roni: take your time — quality over speed.

## Why this round exists (what the previous round got wrong)

Roni reviewed the previous build against his sketches and notes and found
it did not listen. Verified by re-reading the code before this plan:

- The GREEN status bar is still there: `frontend/streamlit_app.py:4334`
  `st.success(plain(notice))` — e.g. "New try started. Your first message
  opens the conversation." on a green bar. Notes 1 and 7 demand it gone.
- "Your progress" card is still there (`streamlit_app.py:995`).
- The hero shows NO Athena image and the text looks bad (notes PDF p.1,
  note 3 screenshot) — the Athena file exists
  (`frontend/static/images/athena-vienna.webp`) but the hero does not
  visibly render it like the sketch.
- The black-white split column is still there (notes PDF p.1, note 2
  screenshot: the pale sidebar column with the profile + Appearance
  toggle). Drop the column; the dark/light toggle must live in the top
  bar instead (old note 1: keep the toggle).
- Setup examples: the previous round added `EXAMPLE_CHOICES` prefill, but
  Roni says the request was skipped — the user must SEE three example
  buttons plus a "+" (custom) option and pick one, instead of writing
  everything himself.
- "How it works" is still the scripted text walkthrough, not a video.
- `MAX_ROUNDS = 10` is hardcoded (`backend/app/models.py:29`,
  `Attempt.max_rounds` returns it); difficulty does not change rounds.
- "Walk away" renders in the on-the-table bar even before round 1
  (`streamlit_app.py:3549`, shown with "Waiting for their first offer").
- `brand_logo()` (`streamlit_app.py:611`) is plain HTML, not a button —
  the logo does not go home. Top-nav "How it works" fires the walkthrough
  via `guide_step`; its behaviour from the negotiations screen is
  untested/broken (note 12).

## Sources read for this plan

- Notes PDF rendered as images: `~/workspace/agora-mind/notes-p-1.png`
  … `notes-p-5.png` (5 pages, all read visually; the text layer is
  RTL-garbled and was NOT trusted). Also the Pages preview
  `~/workspace/agora-mind/pages-preview.jpg` (notes 1–6, first version).
- Sketches (`~/workspace/user/media_library/image/`):
  - Sketch 1 Athena hero: `b8/b88a5242…bf68.jpg` — cream page, full-height
    fluted columns at the far left/right edges, black hero panel, Athena
    (gold helmet/spear) on the right, serif-caps headline left, gold
    "Start practising" button + underlined "See how it works", below:
    "WHAT DO YOU WANT TO PRACTISE?" + 3 marble cards.
  - Practice room: `51/5154f2d9…689b.jpg` — cream page, columns at edges,
    centred chat, BLACK user bubbles, white counterpart bubbles,
    "ON THE TABLE" panel (big number, slider, Your goal / Your minimum,
    Accept offer / Walk away), "Round 3 of 10" top right, chips
    "Give a reason / Offer a trade / Ask a question", input
    "Say it or type it" + send button.
  - My Negotiations: `65/65c70e4a…cabf7.jpg` and composite
    `f2/f2857525…69ad2.jpg` (desktop + mobile).
  - Franklin/Aristotle split: `8b/8baf4cac…fdfe71.jpg` (reference only).
  - Light Caesar hero: `0d/0da27a37…2bb1e.jpg` (reference only).

## The 12 notes → concrete changes

1. **GREEN STATUS BAR MUST NOT BE THERE.** Delete the `st.success`
   notice rendering. Notices (e.g. "New try started…") become neutral
   text in the app's own card/ink styling — no green background, no
   `st.success` anywhere user-facing. Grep-verify: no `st.success` left.
2. **Drop the black-white column.** Remove the sidebar column entirely
   (the pale split column with profile + Appearance). Move the dark/light
   toggle into the top bar (keep it — old note 1). Profile menu: put it
   in the top bar too (small avatar/menu) or drop it if it cannot live
   there cleanly — document the choice. No two-tone split column on any
   screen.
3. **Design like the sketches; hero MUST show the image and read well.**
   The black hero panel renders the Athena image visibly (right side,
   like the sketch) with the serif-caps headline, subline, gold button
   and "See how it works" link — verify by screenshot, desktop + mobile.
   The practice-room counterpart side shows its statue image as in the
   sketch (columns flank the room; counterpart identity is clear).
   Remove the "YOUR NEXT CONVERSATION" card from the hero — it is not
   in the sketch (see also note 11).
4. **"I told you this isn't needed, it just creates clutter."**
   Remove the "Your progress" card (`streamlit_app.py:995`) and audit
   every screen for other leftover clutter panels (steps/level/"The other
   side" remnants, extra captions). If a panel was already asked to be
   removed in an earlier round and is still rendered, remove it.
5. **Setup examples: THREE examples + a "+".** The user picks what to
   practise from THREE example buttons (Ask for a raise / Buy for a
   better price / Quote a client) plus a "+" / "Create your own scenario"
   option — visible on the Overview ("WHAT DO YOU WANT TO PRACTISE?")
   AND as the first step of the setup flow. Picking an example pre-fills
   the setup draft (existing `prefill_from_example`) and shows the
   review card to edit before creating; "+" starts the custom guided
   flow. Verify by screenshot that the three buttons + "+" are actually
   visible.
6. **"How it works" = a VIDEO of REAL usage, short.** Record the running
   app if at all possible (scripted headless-browser screen recording
   of a real practice session: start, pick an example, send a message,
   see the reply). Bundle the video in `frontend/static/` and play it
   on the How-it-works screen. If a real video is truly impossible in
   this environment, build a clear animated visual walkthrough from
   REAL screenshots of the running app with captions, and report
   honestly what is missing and exactly how to produce the video.
   The old scripted text walkthrough is replaced, not kept alongside.
7. **Green bar gone everywhere** (same as 1 — verify on every screen,
   including after creating a try, closing a try, saving feedback).
8. **Difficulty chooses the NUMBER OF ROUNDS: Easy = 3, Medium = 5,
   Hard = 10.** `max_rounds` comes from the scenario's difficulty,
   not a constant: backend `Attempt.max_rounds` derives it from the
   scenario (Easy 3 / Medium 5 / Hard 10); the rounds-limit check in
   `routers/attempts.py`, the round-number validation, fork limits and
   the frontend ("Round X of N", progress segments, "That's N rounds…"
   copy, copy-at-difficulty) all follow it. `MAX_ROUNDS = 10` stays
   only as the absolute DB cap. Update backend + ai-service evals/docs
   that assume 10, and tests. Difficulty is chosen at scenario creation
   (setup) and shown in the room; it is NOT a changeable "practice
   level" in the room.
9. **NO "Walk away" at the beginning.** Hide the Walk away button
   until there is something to walk away from — show it only once at
   least one round exists (rounds_used >= 1). Before that the
   on-the-table bar shows "Waiting for their first offer" with no
   Walk away. Design of the room follows the sketches (note 3).
10. **The model must be GENERIC and handle EVERY input.** Harden the
    reply/assess path so ANY user input gets a sensible reply: typos,
    very long, very short, non-English (Hebrew/Arabic), repeated,
    hostile, emoji, weird characters, numbers only. No 502s, no blocked
    rounds, no crashes. Concretely: an unratable message rates WEAK
    (never `invalid`); a reply that fails validation retries and then
    falls back to a safe, in-character, contract-valid reply instead
    of a 502; overlong input is handled (truncate for the model call,
    keep the stored message). Battery-test with awkward inputs through
    the ai-service endpoints (stub model) and through backend round
    creation.
11. **Info diet — strip what doesn't help the user.** Audit every
    screen and remove non-essential information. Known targets: the
    "Terms at a glance" table (target / walk-away point / agreed /
    "Their best possible offer" — the last column especially is
    overload; keep only what the user needs to decide), the
    "Your progress" card (note 4), the hero "next conversation" card
    (note 3), extra captions. When in doubt, remove it and say so in
    the report.
12. **Tabs + logo navigation.** "How it works" must work from EVERY
    screen (Practise AND My negotiations AND the room), not only from
    Practise. "Practise" goes home (Overview). The LOGO ("AGORA MIND"
    wordmark) is a button that goes home from every screen. Fix the
    routing (`top_nav`, `open_screen`, walkthrough/guide state) so the
    three tabs + logo behave identically everywhere; test from each
    screen.

## Still in force from before

- Sketch 1 (Athena) is the design direction; keep the dark/light
  toggle (now in the top bar); online-only model (no offline fallback);
  generic-substance assessment (real model judges substance, no keyword
  lists); fresh launch opens on Overview; `agora-mind` naming; search
  and microphone are OUT (no dead buttons, no search box, no mic);
  model-unavailable notice in plain friendly words, no docker/compose
  mention; contrast fixes (dark-on-dark text) stay fixed — re-verify
  with `test_contrast.py`; README non-commercial educational note +
  image credits (Athena photo CC BY-SA 3.0, credit required — already
  in `frontend/CREDITS.md`, keep it).

## Design system (from the sketches, applies to every screen)

- Cream page `#F8F5EF`, black hero/room panels, gold `#C9A227`/`#E8C18B`
  accents and rules, ink `#211C17`, terracotta `#AD3B0D` primary.
  Source Serif 4 caps for headings, Inter for body (bundled).
- Full-height fluted columns at the far left/right edges on desktop
  (CSS, as in the previous round); on mobile the columns disappear and
  layouts stack (follow the mobile sketches: hero stacks, cards full
  width, practice chat single column with the on-the-table panel
  above/below the chat as in the sketch).
- Chat: BLACK user bubbles, white counterpart bubbles (as in the
  sketch). On-the-table panel: big gold-dark number, slider with
  goal/minimum ticks, Accept offer / Walk away buttons.
- Top bar on every screen: clickable logo left; tabs
  Practise / My negotiations / How it works right; active tab gold
  underline.

## Verification (like Roni will)

- Run the REAL app (docker compose if available here, else local
  `uv run` of backend + ai-service + frontend with a stub/model) and
  SCREENSHOT every screen at desktop width AND mobile width; compare
  each screenshot against the corresponding sketch and fix every
  visible mismatch. Screenshots are evidence — keep them in the report
  (paths) and describe mismatches found and fixed.
- Full test suites (backend, ai-service, frontend) + ruff clean.
  New/updated frontend tests: no green status bar anywhere (no
  `st.success` user-facing), no Walk away in round 1 (present from
  round 2), difficulty→rounds mapping (3/5/10) in backend + frontend,
  tabs work from every screen, logo→home from every screen, setup
  shows 3 examples + "+", How-it-works video present.
- Battery test for note 10 (awkward inputs) — list the inputs tried
  and the outcome for each.
- Update `AGENTS.md` UI contract + `README.md` + `CHANGELOG.md`.

## Deliverable

- Clean fixed ZIP at `~/workspace/agora-mind/agora-mind-fixed.zip`
  (same exclusions as before), uploaded to Drive (fileId
  `1BBBizfdffCDbzRlmHQStICwMfRIfMOQH`, `drive files update`),
  size/MD5 verified. `CHANGELOG.md` + `README.md` updated.
- Report: point-by-point for EACH of the 12 notes (with file
  references), what the How-it-works video is (or is not), screenshot
  verification summary, test results, Drive link. Honest about
  anything not done and why. Do not message the user.

## What changed during implementation (25 Dec 2026)

- Note 6 (video): recorded for real — 34 s, 1280×800, h264, 1.2 MB at
  `frontend/static/how-it-works.mp4`, plus three real screenshots as the
  slideshow fallback (`frontend/static/how-it-works/how-pick.png`,
  `how-chat.png`, `how-review.png`). Script: `verification/record_video.py`.
- Note 3 (hero): the image file was fine and served; it rendered at height
  0 because Streamlit's `div.stElementContainer` wrapper became its
  containing block and collapsed `height: 100%`. Fixed in
  `frontend/static/agora.css` (`.st-key-overview-header
  >.stElementContainer:has(.hero-athena) { position: static; }`).
- Note 3 (room): no counterpart statue/bust image exists in the repo, so
  the practice room keeps its existing `agora.webp` offer art instead of
  the sketched bust-flanked layout. No new image was invented.
- Note 8 (difficulty): the difficulty picker lives in the set-up's review
  card (`draft_card`, pills "Easy · 3 rounds" / "Medium · 5 rounds" /
  "Hard · 10 rounds", default MEDIUM), not as a separate set-up step.
- Note 10 (fallback): retry-then-fallback at both layers — the ai-service
  endpoints answer 502 to their own caller on validation failure, and the
  backend turns that 502 into the safe fallback (`/reply`) or `WEAK`
  (`/assess`); an unratable message is stored `assessed`/`WEAK`, never
  `invalid`. OFF_TOPIC 422 for genuinely unrelated requests is kept.
- Mobile top bar: the three tabs now share one row. This needed three
  tries: the links container holds the buttons directly (no column
  wrappers), and its `stLayoutWrapper` parent — not the container itself —
  is the flex item that takes the full row. The final rules are at the end
  of `frontend/static/agora.css`, after the generic top-nav rules they
  must beat.
- Proxy bug found and fixed during verification: `httpx` chokes on
  bracketed IPv6 `NO_PROXY` entries (`InvalidURL: Invalid port: ':1]'`);
  `trust_env=False` in `backend/app/ai_client.py` and `frontend/api.py`.
- Verification environment: no Docker on this machine, so the e2e stack
  was local `uv run`-equivalent `.venv`s + a stub AI service
  (`verification/stub_ai.py`, `verification/run_stack.sh`), with Playwright
  screenshots at 1280×800 and 390×844 under `verification/shots/`.
