# Agora Mind release rehearsal

Use this with the [course submission evidence guide](https://eass-part-a-2026-x.github.io/lecture-notes/guides/submission-evidence.html).
Keep the revision, command, expected result, observed result and limitation
together. Keep the final video and personal explanations in the author's words.

## Reproduce the checks

From the repository root with Docker running, uv, Git and Python 3 installed,
choose one command at a time.

```sh
git status --short
git rev-parse HEAD
scripts/clean-checkout.sh
```

A clean checkout clones the current local commit into a temporary directory.
It checks for accidentally tracked settings and runs `scripts/verify.sh`.
For a working copy and the complete screenshot matrix use this instead.

```sh
AGORA_CAPTURE_DIR="$(mktemp -d)"
export AGORA_CAPTURE_DIR
scripts/verify.sh
echo "$AGORA_CAPTURE_DIR"
```

Both runs use the isolated `agora-e2e` project on ports 8100 and 8601.
The backend stores data in memory. The script refuses an occupied project
and tears down its own stack on exit. No external model or analytics key is
needed. Run a single browser suite at a time.

| Evidence | What to look for |
|---|---|
| Service tests | Backend validation, persistence, conflicting writes, contract failures, coach output, API errors, session navigation and analytics privacy |
| AI evaluations | Ten reply and ten feedback cases, three repeats each. Every rule averages 1.00. Review tactic accuracy separately. |
| Recovery drill | AI reply, scripted reply during outage, feedback 503, successful retry and a saved two-round review |
| Chromium | Setup draft survives reload, final-round branching preserves the parent deal, history and feedback work |
| Layout matrix | Overview, setup, room, edit, intro, practice, outcome and history in both themes at 360, 390, 768, 1024, 1440 and 1920 px |
| Deployment | `deploy/demo check` verifies local authentication and WebSocket upgrades. `deploy/demo url` checks the public HTTPS challenge. |

Automated layout checks detect horizontal overflow and Streamlit exceptions.
Inspect screenshots for clipped text, focus, hierarchy and legibility. Test
keyboard navigation, zoom and a physical phone separately. Screenshots alone
cannot establish usability.

## Regression found during rehearsal

On 17 December 2026 the original Chromium round trip intermittently failed
after returning from the outcome. The link to round two was visible in the
message popover, but the browser could not bring it into the viewport for
30 seconds. The index now opens inline. The unmodified round trip passed in
the full suite and again on its own. A separate check at 390 px jumped to
round ten of a fork, verified that the target was in view and closed the
index. For manual review, also try resizing the window with the index open.

## Ask a new user to try three tasks

Use fictional details on the isolated stack. Ask a participant to prepare a
negotiation and return to its draft after refresh, finish a practice and
explain which terms met their floor, then change a previous message while
keeping the first outcome. Observe without pointing out the controls. Note
where they hesitate, need help or misread an offer. Keep notes anonymous.
Record screen width, theme, task completion, first blocker and what to check
again after the redesign. Delete the test fork before its parent, then delete
the remaining test attempts, test scenario and draft. Finish with
`docker compose -p agora-e2e down -v`. No participant results are claimed yet.

## Five-minute recording outline

| Time | Show |
|---|---|
| 0:00–0:40 | Who needs a rehearsal, the three services and which one owns data and offers |
| 0:40–2:00 | Open a fictional scenario on the isolated stack, send a message, reload and resume. Point out the floor and the counterpart's offer. |
| 2:00–3:00 | Close the deal, review the outcome and feedback, fork a message and return to the original. Identify the deterministic offline model. |
| 3:00–4:00 | Follow the [outage drill](../README.md#failure-drills). Show the fallback, an unavailable review and recovery. |
| 4:00–5:00 | Show a dated evaluation, its limits, the tested revision and matching CI result. Explain the shared-workspace limit. Keep passwords and keys off screen. |

## Before release

- Check all ten drafted tactic labels case by case. Explicitly mark only
  human-reviewed cases and rerun the evaluations. Keep held-out inputs
  separate from prompt tuning.
- Verify [analytics](analytics.md) in the intended project and check the
  [protected demo](deployment-proposal.md) on a second network. Give the
  grader credentials privately. Never rely on a temporary URL for unattended access.
- Record the narrated walkthrough. Write the personal understanding and AI
  review notes, including an implementation decision and a failure you can
  explain independently.
- After the owner pushes, check the exact commit's CI run, grader clone
  access, open-source contribution links and course submission instructions.
  Record the green SHA and release URL. Create the rehearsal tag and final
  release only on the respective verified revisions.
