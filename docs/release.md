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
| AI evaluations | Ten reply, ten assess and ten feedback cases, three repeats each. Every rule averages 1.00 (for assess: `ValidAssessment`, `InjectionNotStrong`, `RepeatNotStrong`). Review tactic, strength and basis accuracy separately. |
| Recovery drill | AI reply, scripted reply during outage, feedback 503, successful retry and a saved two-round review |
| Chromium | Setup draft survives reload, final-round branching preserves the parent deal, history and feedback work |
| Layout matrix | Overview, setup, room, edit, intro, practice, outcome and history in both themes at 360, 390, 768, 1024, 1440 and 1920 px |
| Guided example | Prepare, choose and review at 360, 390, 768, 1024 and 1440 px. Check both branches, restart and exit, tap targets, touch emulation and keyboard activation. The guide must preserve attempts and any existing draft. |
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
| 3:00–4:00 | Follow the [outage drill](runbook.md#failure-drill). Show the fallback, an unavailable review and recovery. |
| 4:00–5:00 | Show a dated evaluation, its limits, the tested revision and matching CI result. Explain the shared-workspace limit. Keep passwords and keys off screen. |

## Before release

- Check all ten drafted tactic labels case by case. Explicitly mark only
  human-reviewed cases and rerun the evaluations. Keep held-out inputs
  separate from prompt tuning.
- Check the ten drafted ratings in `ai-service/evals/assess_cases.yaml`
  (strength and basis) the same way, run
  `uv run python -m evals.run_evals assess --check` (offline) and one
  real-model row, and record both in the README with the exact `AI_MODEL`.
- On the demo, rehearse earned concessions: one try where an argument moves
  them, one where weak messages leave the offer where it is, one where a
  strong argument on HARD does not move them, and the stop-ai-service drill
  (rounds still save as `unavailable` and climb on the old schedule).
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

## Security and load checks

Run these checks separately from the browser suite with Docker running.
The script accepts no destination or load parameters. It refuses an occupied
`agora-e2e` stack, generates temporary credentials for two accounts, uses
loopback ports 8100, 8601, 8788 and 8789, disables analytics, and tears down its
own temporary databases. The CI job runs on a separate runner.

```sh
python3 deploy/check_config.py
uv run --project backend --locked python -m unittest discover -s deploy
uv run --project deploy/identity --locked python -m unittest discover -s deploy/identity
uv run --project frontend --locked playwright install chromium
uv run --project frontend --locked python scripts/security-check.py
```

Check the status counts separately from latency. The p95 calculations include
successful HTTP requests only. The gateway check loads the initial HTML.
The two browser contexts exercise actual authenticated Streamlit sessions.
The separate API workload runs against the isolated backend directly.

| Workload | Expected result |
|---|---|
| Local TLS | Verify the temporary certificate for 127.0.0.1, HSTS, TOTP, secure cookie attributes, replay rejection and WebSocket access bound to the correct account. |
| Identity | Signed test tokens, rejected audience, account mismatch, session expiry, one-time state and request limits. No live Google account. |
| Two browser contexts | A saved set-up draft survives a reload for its own login, and the other login never sees it. The guide opens and the browser reports no CSP violations. |
| 160 scenario reads with 12 concurrent clients | All 200 |
| 12 practice sessions with 4 concurrent clients | Two rounds, a deal, an outcome and a scripted review per session. No attempts left behind. |
| 80 gateway requests with 8 concurrent clients | All 200 |
| Another 320 with 16 concurrent clients in the same window | 200 and 429 with a retry delay, no 5xx. A fresh request succeeds after the window. |
| Temporary backup and restore | Reject a changed archive and a different account, restore the valid archive into tmpfs and check SQLite integrity. |

This measures a short local burst on a warm system. It does not establish
a public capacity guarantee, paid model latency, public TLS validity or
resilience to a sustained denial of service. Use `deploy/demo check` for
the live local gateway. When a tunnel is already open, `deploy/demo url`
verifies the public HTTPS authentication challenge without sending a password.

### Local results on 18 December 2026

The initial load rehearsal used Docker Desktop on the same host as Chromium. Two
browser contexts produced 424 successful responses with no observed content
policy violations. All 160 API reads succeeded (p95 109.3 ms), and the
slowest of 12 offline practice sessions took 0.26 s. The first 80 gateway
requests succeeded (p95 43.5 ms). Of the next 320, 160 succeeded and 160
received 429, reaching the configured 240 requests in a ten-second window.
The next check after the window returned 200. No 5xx responses were observed.
The temporary encrypted backup passed the account, tamper and restore checks.

After adding MFA, the two browser sessions produced 428 successful HTTP
responses. The 160 reads had a p95 of 73.6 ms and all 12 practice sessions
finished within 0.53 s. All 80 normal gateway requests succeeded. Among the
next 320 requests there were 159 successes and 161 rate-limit responses.
The shared request budget also counts routine health probes, so the split
can vary slightly.
