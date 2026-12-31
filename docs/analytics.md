# Measuring practice with PostHog

The product already emits eight event types. See [what gets sent](#what-gets-sent).
Tracking is opt-in at installation time. A random session ID joins screen
views to backend actions. Each browser reload starts a new session. Keep
the project dedicated to this app. Tell participants about the counts before
they use it.

## What gets sent

Nothing is sent unless `POSTHOG_API_KEY` is set. It is empty in tests, CI and
the isolated test stack.

| Collected | Never collected |
|---|---|
| Screen views: `overview`, `setup`, `room`, `practice`, `outcome` | Titles, messages, arguments, counterpart names, labels |
| `scenario_created` (kind, number of items, difficulty), `scenario_copied` | The display name, the avatar or any profile data |
| `attempt_started`, `round_sent` (round number, who wrote the reply — `"ai"`, or `"scripted"` on older rounds —, how the argument was assessed, its rating and whether it moved them), `attempt_forked` | Numbers you typed (now, floor, target) or the offers |
| `attempt_closed` (deal or not, rounds used, the verdict per item) | IP-based location (GeoIP is off) |
| `feedback_requested` (ok, unavailable or invalid) | |

## Connect an installation

Use the project token and ingestion host from the same project's settings.
For the EU use `https://eu.i.posthog.com`. For the US use
`https://us.i.posthog.com`. Keep credentials out of screenshots, commits,
terminal history and chat.

| Installation | Ignored file | Project token | Ingestion host | Apply |
|---|---|---|---|---|
| Protected demo | `deploy/.env.demo` | `DEMO_POSTHOG_API_KEY` | `DEMO_POSTHOG_HOST` | `deploy/demo up` |
| Private app | `.env` | `POSTHOG_API_KEY` | `POSTHOG_HOST` | `docker compose up -d --wait` |

An empty token disables tracking after applying the settings again. Only
the project token belongs in these settings. Automated checks always run
with capture disabled or a fake client.

## Build the dashboard

Preview locally with `python3 scripts/posthog_dashboard.py`. This prints
each insight's definition without reading a key or making a network call.

To create the dashboard in your own project, use its numeric ID in place
of 12345 and select `eu` or `us`. At the hidden prompt enter a temporary
[personal API key](https://posthog.com/docs/api) with dashboard and insight
read/write access scoped to that project. Revoke it after provisioning.

```sh
python3 scripts/posthog_dashboard.py --apply --region eu --project 12345
```

The script uses the [dashboard](https://posthog.com/docs/api/dashboards)
and [insight](https://posthog.com/docs/api/insights) APIs. It adds missing
titles on **Agora Mind · Practice and feedback**. Rerunning skips existing
tiles of the same name, including manually edited ones. Renaming a managed
tile creates room for a replacement on the next run. Run one installer at
a time. The script never deletes anything or follows redirects.

## Read the results

The five ordered funnels use a 30-day lookback and a one-day conversion
window. They count sessions that reached those actions in sequence.
Different attempts can contribute steps in the same session. Direct API
traffic without a session ID groups under `anonymous` and can distort
funnels. The three aggregate tables exclude that fallback ID.

| Question | How to read the dashboard |
|---|---|
| Does the Overview lead to practice? | Overview → start → message. Direct links and resumed tries can skip steps. |
| Does setup lose people? | Setup → scenario created. A saved draft may be completed in another session. |
| Do people reach a decision? | Start → message → close, including walking away. |
| Do people ask for coaching? | Close → feedback request. The failure table distinguishes service problems. |
| Do people branch? | Message → fork. This measures use, without comparing the quality of two outcomes. |
| How long is a try? | Mean rounds across closed attempts, including closures with zero rounds. |
| How reliable are replies? | Percentage of ordinary sent rounds answered by the AI service (a round the AI service could not answer is a 503, not a fallback). Forks emit their own event. |
| How reliable is feedback? | Unavailable or invalid responses divided by requests that reached the coach. Retries by a user are separate requests. |

With no events, a blank ratio means no sample. Always report the denominator
and time range alongside a rate. A session count cannot establish how many
individuals used the product.

## Verify without recording a test negotiation

Run `python3 -m unittest discover -s scripts` for offline dashboard checks
and `scripts/verify.sh` for SDK capture, disabled mode, privacy, header and
browser tests. For a configured installation, open Overview once, then
open an existing room without editing anything. Check the tracking notice,
then look for two `screen_viewed` events with one ID in PostHog. Inspect
properties for unexpected text. Confirm the eight dashboard tiles render.
Check write events only from ordinary consenting use. The e2e stack
deliberately sends no events to a live project.
