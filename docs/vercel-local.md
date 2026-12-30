# Public Vercel URL with the existing local Gemini/Gemma server

The React production build and one Node API forwarding function run on the
personal Vercel Hobby project `capitan-ronik/agora-mind`. Visitors use
`https://agora-mind-capitan-ronik.vercel.app` without a password or QR code.
The public demo backend, its persistent SQLite database and the AI service
remain in the existing `agora-demo` Docker project on the Mac. The forwarding
route requires no backend source changes. Gemini remains primary, with local
Gemma used on quota exhaustion and, in the demo's enabled overload mode,
temporary Google 503 responses.

This is not an independent cloud backend: the Mac, Docker and internet must
stay available. All visitors share the separate public demo database, never
the protected grader database or the private app's `backend-data` volume.

## Publish

Sign in once with `npx vercel login` from `frontend-web`. The account must
have access to the personal Hobby scope above. No GitHub organization install,
commit or push is needed for a CLI deployment of the reviewed local files.

Keep `DEMO_REACT=1`, `DEMO_PUBLIC=1`, `DEMO_LOCAL_MODEL=1` and `DEMO_GEMINI=1`
in the existing private `deploy/.env.demo`. Start the app, run verification,
then publish from the repository root:

```sh
deploy/demo up
python3 deploy/vercel.py publish
python3 deploy/vercel.py status
```

The helper links **only `frontend-web/`**, creates a private route-registration
key in ignored `deploy/.env.vercel` and adds it to Vercel as a sensitive
server-only `AGORA_BRIDGE_KEY`. It deploys the reviewed frontend/API files,
sets the production alias and starts a local route watcher. No Google key,
database, demo password, authenticator seed or Vercel account token is uploaded.
The frontend's `.vercelignore` excludes local environment files and test output.
CLI link metadata and OIDC files in `frontend-web/` remain ignored.

If Vercel reports `confirmation_required` for `AGORA_BRIDGE_KEY`, `publish`
stopped before deploying: replacing the stored key needs the account owner's
approval. The key does not have to change for a code-only deployment.

## Public address: Tailscale Funnel

The current tunnel is [Tailscale Funnel](https://tailscale.com/kb/1223/funnel):
a fixed `https://<mac>.<tailnet>.ts.net` address, no domain needed, and visitors
install nothing. It needs the signed-in Tailscale app with Funnel and HTTPS
enabled for the account, and `DEMO_HOST=<mac>.<tailnet>.ts.net` in
`deploy/.env.demo`, so that Caddy accepts only that host.

```sh
deploy/demo up
deploy/demo funnel               # replaces any other tunnel
python3 deploy/vercel.py start
```

It serves only the public gateway on port 8787, and refuses to start for the
password-protected demo. A failed check does not close it; the watcher turns it
on again and never moves back to localhost.run by itself. `deploy/demo fallback`
is the manual way back. Funnel is in beta and has an unpublished bandwidth limit.

Measured on 30 December 2026: 7 KB took about 0.55 s, against 8-10 s through
the throttled free localhost.run tunnel. A 75-second response arrived whole, and
after the Funnel was turned off the site was back within 77 seconds. Cloudflare
Quick Tunnel addresses never appeared in DNS that day, so it was not used.

## Route renewal and shutdown

`deploy/vercel.py` checks the public tunnel and the Vercel API every 30 seconds.
It renews the route when the provider announces a different hostname, a health
probe fails, or five minutes have passed. The route lives in the function's
regional Vercel Runtime Cache for 15 minutes, not in a build or browser bundle.
All API requests use the same `fra1` region. No config-store provisioning,
project redeployment or monthly Global Config writes are needed for renewals.
The only cached value is a public tunnel origin; user records stay in SQLite.
Cache eviction, network failure or provider disruption can still briefly
interrupt practice until the next successful renewal. Requests are never
automatically resent after a mutation fails.

The watcher runs independently of the shell that started it, uses a private
log/PID/lock under `deploy/.env.vercel.*`, and prevents idle sleep while running.
It does not restart Docker after a reboot or automatically resume after login.
Resume with `deploy/demo up` and `python3 deploy/vercel.py start`.

```sh
python3 deploy/vercel.py sync    # verify and renew now
python3 deploy/vercel.py status  # watcher and public API health
python3 deploy/vercel.py stop    # stop renewal, clear the cached API route
deploy/demo hide                # also stop renewal, then close the public tunnel
```

`stop` alone leaves the separately managed tunnel running; use `hide` to close
public access to the Mac. The Vercel static page remains published and shows
an unavailable state for data/practice while its server is disconnected.
The free account remains subject to Vercel's function, transfer and Runtime
Cache allowances; no paid plan or add-on is enabled by these commands.

## Boundary and verification

`frontend-web/server/bridge.mjs` allowlists backend paths and methods, caps
bodies at 400 KB and requires the exact browser origin on public writes.
An explicit `/api/:path*` rewrite invokes `api/bridge.mjs`, passing the logical
API path separately so nested attempt/scenario routes work in the Vite deployment.
It strips cookies and authorization before calling the public Caddy gateway.
Only the private registration endpoint accepts the route key, and it only
accepts HTTPS origins from the three supported tunnel domains after verifying
backend health. The key never goes to a tunnel. The existing local gateway
retains its size, origin, rate and AI concurrency limits. The bridge does not
compute offers, inspect the database, choose providers or retry writes.

```sh
npm --prefix frontend-web test
npm --prefix frontend-web run check
npm --prefix frontend-web run build
ai-service/.venv/bin/python -m unittest discover -s deploy -p 'test_vercel.py' -v
deploy/vercel/check_e2e.sh
```

The e2e script refuses an existing `agora-e2e` stack, guards the backend's
tmpfs mount before browser use, and exercises the production forwarding
handler with an in-memory cache and a local-only transport adapter. It checks
desktop/mobile entry without credentials, deep links, mutations, a real local
Gemma round and cache-route replacement. It deletes its synthetic attempt and
scenario and tears down the e2e stack with volumes in an EXIT trap. It never
writes test records to the live Vercel site or uses Google for verification.

After publishing, these read-only checks verify actual function/cache/tunnel
integration without creating negotiation records:

```sh
curl --fail https://agora-mind-capitan-ronik.vercel.app/
curl --fail https://agora-mind-capitan-ronik.vercel.app/api/health
```

## Observed verification — 29 December 2026

37 frontend/proxy tests and 16 deployment unit checks passed, as did the
production build and format/lint checks. Desktop/mobile e2e checks passed with
the explicit Vercel rewrite simulated, including scenario creation, a real
Gemma round, close/outcome and replacing a cached route. The two measured local
Gemma rounds took about 32 and 35 seconds. The script removed its attempt and
scenario and then removed the e2e stack and volumes.

The live Hobby deployment returned React HTML without a login challenge
(`Content-Disposition: inline`, not an attachment). The live API reported
`google:gemini-3.5-flash-lite`. A nested scenario-summary read and validation of
an existing item through the non-storing `/items/check` endpoint both returned
200. No live negotiation records were created, changed or deleted to verify
deployment. The local watcher was running and its public API health was `ok`.

## Overload and read recovery — 29 December 2026

The demo enables `AI_FALLBACK_ON_OVERLOAD=1` and a separate
`AI_BUSY_COOLDOWN_SECONDS=60` cooldown. With `AI_BUSY_RETRIES=2`, Google 503s
get at most two extra attempts (0.35 / 0.75 seconds plus small jitter) before
handing the same operation to local Gemma. Later requests avoid the overloaded provider
until the pause expires. Successful Google responses still use Gemini. Quota
429s keep their independent cooldown; credentials, invalid output and timeouts
are not hidden by changing models. Existing quota-only behavior remains the
standalone default without the opt-in setting. No backend source is changed.

Transient read failures no longer replace an already loaded conversation.
Its text remains visible, and **Reload conversation** retries only reads.
An initial failed load also offers that button; a genuine 404 keeps the missing
record behavior. The corrected new browser test dispatches visibility changes
to the same window event target used by the query library. Existing test
assertions were not relaxed.

The public Caddy gateway now gzip-compresses JSON. In the isolated check, a
7,415-byte scenario list was 1,785 bytes over the tunnel. This reduces traffic
under the free provider's bandwidth limit; it does not remove that limit.

```sh
(cd ai-service && uv run pytest -q)
npm --prefix frontend-web test
npm --prefix frontend-web run build
deploy/vercel/check_resilience.sh
```

Observed: 286 AI unit tests and 37 frontend/proxy tests passed. With the primary
agents forced to return 503 in `agora-e2e`, real local Gemma completed a saved
round in about 25 seconds. All three desktop/mobile recovery tests passed,
preserving unsent text without posting another round. Synthetic attempts and
scenarios were deleted, and the complete tmpfs stack was torn down. No Google
API requests or live database writes were used to verify the injected outage.

After enabling two short Gemini retries, 306 AI tests passed. The isolated
drill verified exactly three Google 503 attempts followed by a real Gemma
reply and a saved round (42.39 seconds including the full proxy path). The
three browser recovery checks passed again, and all e2e data was removed.
Synthetic direct-provider diagnostics and their limits are documented in
[the Gemini guide](gemini.md#diagnosing-intermittent-503s).
