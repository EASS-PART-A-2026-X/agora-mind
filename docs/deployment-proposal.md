# Share a protected Agora Mind demo

The demo runs on your own computer. The grader and up to four invited
accounts each get a dedicated Streamlit process, backend and SQLite volume
in the `agora-demo` Compose project. The original grader data stays in
`agora-demo_demo-data`. New guest volumes start with synthetic examples.
The offline Pydantic AI models need no API key. The demo caps them at
500 runs per UTC day per process. Restarting the AI container resets the count. There is no cloud VM bill.
The computer must stay awake with Docker running.

## Share the React interface from this computer

### Public entry without passwords or QR codes

Set `DEMO_REACT=1` and `DEMO_PUBLIC=1` on separate lines in the ignored
`deploy/.env.demo`, then run `deploy/demo up` followed by `deploy/demo fallback`
(or `deploy/demo share` for Cloudflare). Visitors open the printed HTTPS URL
directly. There is no password, verification form or account selection.
Existing Gemini-first/Gemma-on-quota settings remain unchanged.

This mode starts a separate `agora-demo_public-demo-data` SQLite volume. The
protected grader and guest data are retained and never copied into it.
All public visitors share the public scenarios, profile, draft and history,
and can change them; use fictional content. Model credentials remain server-side.
The API keeps its endpoint allowlist, exact-origin checks, size and rate limits.
The public tunnel probe verifies both React HTML and API health; an expired
provider page is not treated as a working app. Password/factor settings are
retained but unused. Remove `DEMO_PUBLIC=1` and run `deploy/demo up` to restore
the protected workspace and its previous data.

This remains hosting on this computer: it must stay awake and online, and
free tunnel URLs can change. It is not a Vercel deployment or a permanent URL.
The [Vercel/Render path](react-web.md#free-deployment-vercel-static-ui--one-render-container)
requires the corresponding deployment accounts. A remote deployment also needs
a reachable local Gemma endpoint if it is to preserve local quota fallback.

Verify public mode only against isolated tmpfs data:

```sh
ai-service/.venv/bin/python -m unittest discover -s deploy -p 'test_public_demo.py' -v
ai-service/.venv/bin/python -u deploy/public/check_e2e.py
```

The second command builds `agora-e2e` using the standard model/e2e overlays,
checks direct unauthenticated desktop/mobile entry without downloads, tests
public-host reads/writes and rejects foreign origins. It deletes its synthetic
scenario and tears down the stack and volumes in `finally`. It does not send
test data to Google or use a live tunnel. On 28 December 2026 these checks passed.

### Protected entry

The same protected tunnel can serve the production React build instead of
Streamlit. No Vercel or Render account is needed. On a fresh installation run
`deploy/demo init` once, then add these **separate lines** to the private,
Git-ignored `deploy/.env.demo` (keep the existing password and other settings):

```dotenv
DEMO_REACT=1
DEMO_LOCAL_MODEL=1
```

`DEMO_LOCAL_MODEL=1` uses the existing Docker Model Runner Gemma configuration;
the model must already be installed and available, as for the local app.
Without that line there is no model, and live negotiation returns 503.
The separate demo databases remain persistent; this does not expose or copy
the private installation's `backend-data`. Existing demo data is kept.

To use **Gemini first, Gemma on provider quota or temporary overload**, also add
these settings privately to `deploy/.env.demo`:

```dotenv
DEMO_GEMINI=1
GOOGLE_API_KEY=your-private-key
GEMINI_MODEL=gemini-3.5-flash-lite
AI_QUOTA_COOLDOWN_SECONDS=60
```

Keep `DEMO_LOCAL_MODEL=1`; it supplies the Gemma fallback connection.
The helper adds the Gemini overlay after the local model and caps cloud runs at
200 per UTC day (`GEMINI_DAILY_REQUEST_LIMIT` changes it); after that only local
Gemma answers. With `AI_BACKUP_MODEL` and `GROQ_API_KEY` in `deploy/.env.demo`,
Groq comes before Gemma, counts against the same cap and also receives the
negotiation text: see "Full chain" in [model routing](gemini.md). Without them:
Google HTTP 429 (request,
token or daily quota) switches that request to Gemma; subsequent requests
use Gemma for 60 seconds, then retry Gemini. Timeouts, invalid credentials
and other provider failures do not switch to Gemma, except that the demo
overlay now explicitly enables `AI_FALLBACK_ON_OVERLOAD=1`: Google HTTP 503
retries Gemini up to twice (`AI_BUSY_RETRIES=2`) before handing the same
request to Gemma and starting a separate 60-second busy cooldown. A successful
retry stays on Gemini without a cooldown; the existing total deadlines apply.
Both cooldowns recover automatically; neither restarts or duplicates a backend
round. The key is passed only
to the AI service, never React. This explicitly enables cloud inference:
negotiation text is sent to Google. See [model routing](gemini.md).

Verified on 28 December 2026: 25 offline Gemini routing tests passed, and the
isolated e2e Gemini smoke check completed two rounds (about 4.2 and 7.4 s)
and saved coaching feedback (about 3.6 s), reporting
`google:gemini-3.5-flash-lite` throughout. Its synthetic records and e2e stack
were removed. The live protected React demo subsequently passed its read-only
login/health checks with Gemini selected and the application daily cap disabled.

```sh
deploy/demo up
deploy/demo check
deploy/demo enroll grader
deploy/demo share
```

Open `http://127.0.0.1:8787` locally with the grader password from
`deploy/.env.password`. Enroll privately by scanning the QR in an authenticator.
`share` prints a verified temporary HTTPS URL. Visitors need their assigned
login, password and authenticator code. The React page, assets and `/api`
all use that one URL. `deploy/demo url` prints the active address again;
`deploy/demo hide` closes it. If Quick Tunnel is unavailable, use
`deploy/demo fallback`. Addresses can change when a tunnel is recreated.
The computer must stay awake, online, and running Docker for either tunnel.

Guest invitation, revocation, backups and optional Google identity work as
before. `deploy/demo invite visitor1` creates a separate backend, database
and React gateway for that login; enroll it before sharing its credentials.
There is no public registration. Up to four invited guests plus the grader
are supported. Concurrent AI requests still share the host's local model.

Caddy checks the exact browser origin on React writes after authentication
and the second factor. It then normalizes the internal API Origin to
`http://localhost:8787`, the only origin trusted by the private React gateways.
This supports changing tunnel hostnames without wildcard API origins or
exposing a backend port. Caddy strips login credentials and factor cookies
before forwarding. The React gateway continues to enforce its endpoint,
request-size and rate limits. Switching modes requires `deploy/demo up`;
removing `DEMO_REACT=1` restores Streamlit with the same demo data.

For backend analytics, keep `DEMO_POSTHOG_API_KEY` and `DEMO_POSTHOG_HOST` in
the same private configuration as described in [analytics](analytics.md).
This hosting switch adds no React screen-view instrumentation.

### Verify the React tunnel configuration in isolation

```sh
python3 deploy/check_config.py
ai-service/.venv/bin/python -m unittest discover -s deploy -p 'test_guard.py'
npm --prefix frontend-web ci
npm --prefix frontend-web exec -- playwright install chromium
ai-service/.venv/bin/python deploy/react/check_e2e.py
```

The last command requires Docker and the already installed local Gemma model.
It refuses an existing `agora-e2e` stack, builds its own stack from the normal
model and e2e overlays plus the protected React configuration, and uses only
tmpfs databases, synthetic credentials and temporary authenticator seeds.
It checks desktop/mobile rendering in Chromium, assets, SPA deep links,
authenticated API routing, public-origin
second-factor login, origin rejection, guest isolation and a real local-model
round. It deletes its synthetic attempt and scenario and runs Compose
`down -v --remove-orphans` in a `finally` block. No live PostHog capture or
public tunnel is used by this check. The existing demo and private app stay up.

Verified on 28 December 2026: the rehearsal passed desktop/mobile Chromium
rendering, public-host authentication through Caddy, one real Gemma round,
API writes and guest isolation. The two measured local-model rounds took
about 29 and 17 seconds. These are AI generation times, not navigation
measurements. Public Internet latency and a live tunnel are not measured by
the isolated rehearsal. All test records, containers and networks were removed.

**Each login gives full access to its own workspace.** Use fictional
negotiations only. Anyone who knows that login can see and change its drafts, tries
and profile. Never share one login between unrelated visitors. Use the disposable `agora-e2e` stack for automated checks and
practice records, and keep real negotiations on the private installation.

## Start privately

Use Python 3.11+, uv and Docker with a recent Compose plugin supporting `!override`
(2.24.4 or later). Run from the repository root.

```sh
python3 deploy/check_config.py
deploy/demo init
deploy/demo up
deploy/demo status
```

The first command checks the combined configuration with placeholder values.
It needs no network or Docker daemon. `init` is a one-time action. It uses
Caddy to hash a random password, creates two private files and refuses to
overwrite them. The login is **grader**. Find the password in
`deploy/.env.password` on the host. The bcrypt hash lives in `deploy/.env.demo`.
Both files are ignored by Git. Keep them private and out of recordings.

Open [the local demo](http://127.0.0.1:8787). Only Caddy publishes a port, on
loopback. Its [password check](https://caddyserver.com/docs/caddyfile/directives/basic_auth)
covers every route, including [WebSocket upgrades](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#streaming).
Caddy strips the Authorization header before forwarding to Streamlit.
The backend and AI service have no host ports. The AI network is internal.

`deploy/demo up` also runs `deploy/demo check`. It expects 401 on the page,
stream and health paths without a login, 421 for an unknown host and 200 on
both the authenticated page and health endpoint. It also checks for a 403
on insecure forwarded requests. It checks the local authenticated 101
WebSocket upgrade and denies simulated public upgrades without the second
factor. It verifies guard access to the private authenticator files without
printing them. These checks create no records.

## Issue individual logins

Run these commands privately. First hide any active public tunnel. Replace
`visitor1` with a unique name (2–20 lowercase letters and digits, starting
with a letter). Give the visitor only their own password, separately from
the link. The helper creates no public URL when issuing credentials.

```sh
deploy/demo invite visitor1
deploy/demo enroll visitor1
deploy/demo check
deploy/demo backup visitor1
```

Find the password in `deploy/.env.accounts/visitor1.password`. Use
`deploy/demo revoke visitor1` to disconnect sessions and remove its login.
Revocation briefly stops the gateway for everyone and leaves the guest's
volume in place. Disabled names cannot be reused. Back up first. Always use
the helper, which generates the per-login Compose overlay. Keep the private
account directory, login files and encryption key outside version control.
Basic authentication is cached by browsers. Use a fresh private window for
each login, close all private windows when done and revoke temporary accounts.
There is no self-registration.

## Enroll an authenticator before sharing

The local loopback login keeps the existing password. Every public login
requires that password and a six-digit TOTP. The helper creates a unique
random seed for each account under `deploy/.env.factors/`. The guard
mounts these files read-only. Keep the directory private (0700) and its
files owner-only (0600). Back up these secrets separately and securely.

In a private terminal on the host, run the command for the intended account.

```sh
deploy/demo enroll grader
```

Scan the QR with an authenticator such as Google Authenticator. Repeat
with each guest name on their own device. A QR grants lasting access to
that factor. Never include it in a screenshot, a recording or a message
with the password. Avoid enrollment while screen sharing. Use an encrypted
channel separate from the password if the guest is remote.

The first valid code after guard startup is from the next 30-second interval.
Each code works once. Five attempts per account per minute are allowed.
The session cookie is Secure, HttpOnly, host-only and SameSite=Lax. The
guard binds the session to a login and hostname for 30 minutes. New HTTP
requests and socket upgrades then require fresh verification. Existing
WebSockets can run up to 30 minutes from connection. Refresh the page to
verify again. Use `deploy/demo signout` to disconnect all sockets immediately
and invalidate guard sessions. This leaves browser-cached Basic credentials
and the permanent authenticator seeds intact.

## Optional Google identity check

For a fixed HTTPS domain, Google OpenID Connect can additionally require
a specific Google account after password and TOTP. The temporary rotating
tunnel URLs are unsuitable for this setup. Register the exact redirect
URI `https://YOUR_DOMAIN/_access/callback` for a Google Web application.
Set `DEMO_HOST` to that domain in `deploy/.env.demo`. Create a private
`deploy/.env.factors/google.json` using the structure below. Replace the
example values locally, never in Git. Bind only trusted subject identifiers
from previously verified accounts. Google identifies accounts by
[`sub`, which stays stable across email changes](https://developers.google.com/identity/openid-connect/openid-connect).

```json
{
  "host": "demo.example.org",
  "client_id": "your-id.apps.googleusercontent.com",
  "client_secret": "replace-locally",
  "subjects": {"grader": "the-verified-google-subject-id"}
}
```

Hide public access before changing the file. Set permissions with
`chmod 600 deploy/.env.factors/google.json`, run `deploy/demo up` and
`deploy/demo signout`. The helper adds outbound connectivity for the guard
only when Google is configured. The callback checks one-time state, PKCE,
signature, issuer, audience, expiry, nonce and subject. Only the openid
scope is requested. No Google tokens are persisted. Unlisted users still
need password and TOTP. Test with the real client before relying on this
optional policy. The local test suite uses signed synthetic tokens.

## Protection and limits

The gateway routes using Caddy's verified user ID. It checks the WebSocket
origin against the requested host, caps HTTP bodies at 512 KB, denies HTTP
uploads and writes to Streamlit, and sets frame, content, referrer and permissions
policies. The TLS providers terminate HTTPS. Public hosts require forwarded
HTTPS and receive HSTS for one day. Local HTTP is for loopback only. The
content policy permits inline code required by the current UI.

A private one-worker guard returns 429 with `Retry-After`. Shared limits are
240 non-asset requests and 1,500 static files per 10 seconds, 40 authenticated
WebSocket upgrade attempts and 12 unfamiliar credential attempts per minute.
The guard uses a keyed digest in memory. Caddy verifies credentials on every
request. The cache and counters reset when the guard restarts. A shared
budget can delay other visitors under heavy load. View aggregated warnings
with `docker compose -p agora-demo logs --tail 30 guard`.

Streamlit limits messages to 4 MB. WebSocket connections close after 30 minutes
and require a valid session to reconnect. Each demo frontend admits at most 90 write requests per
minute, including at most 30 round, fork and feedback requests, across all
tabs for that login. The shared offline AI service retains its daily cap.
Live SQLite volumes rely on host disk encryption at rest.
On macOS, check `fdesetup status` and confirm the volume holding the
active Docker disk image is FileVault-protected in Disk Utility. Check
again after moving the Docker image. Disk encryption does not protect
data from processes with permission to read the unlocked volume. Use fictional data. The local and development stacks
do not have this gateway and must stay private.

## Share over HTTPS for a class session

```sh
deploy/demo share
deploy/demo url
```

`share` first checks local access controls, then starts a
[Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).
Both commands wait for a Basic authentication challenge over public HTTPS
before printing the address. They send no credentials to the public address.
The client requires a valid certificate for the hostname and TLS 1.2 or
newer. If the login check fails after retries the helper closes the tunnel.
If setup is interrupted, confirm with `deploy/demo status` and use
`deploy/demo hide` to stop any remaining tunnel. Avoid sharing a URL until
it passes the check.
Cloudflare terminates HTTPS and relays requests to Caddy. Keep the password
separate from the URL and share access privately. Check from a different
network that a signed-out browser gets a login challenge and that the
authenticated Overview finishes loading. A health check alone cannot verify
Streamlit's WebSocket connection.

A Quick Tunnel requires no account or domain. It is intended for testing
and short demos. The address changes when the tunnel is recreated. There
is no uptime guarantee, and Cloudflare limits concurrent in-flight requests
to 200 and excludes server-sent events. Allow a moment for DNS to propagate.
If the address cannot be reached, check `deploy/demo status` and network
access before starting a fresh tunnel.

```sh
deploy/demo hide
```

This ends Quick Tunnel access and keeps the private stack running. The tunnel
does not restart automatically. An existing tunnel stays public through
an app update, so run `hide` first for private maintenance.

## Fallback if the Quick Tunnel fails

On macOS or Linux with OpenSSH installed, use the free
[localhost.run tunnel](https://localhost.run/docs/http-tunnels). The command
closes the previous demo tunnel before starting its replacement.

```sh
deploy/demo fallback
deploy/demo url
```

The only forwarded port is the password-protected gateway on 127.0.0.1:8787.
The helper requests HTTPS proxy headers explicitly. Caddy refuses plain HTTP
on the temporary domain. The provider terminates TLS and can see traffic,
including the demo login. The gateway response observed on this free tier
included the host's public IP address in an `X-Backend-Addr` header. Give the
link only to the intended grader and close the tunnel after use. Use this installation's unique generated password
only. The helper disables local SSH keys and agent access and pins the
[provider's ED25519 public key](https://localhost.run/docs/security)
in `deploy/known_hosts`. If verification fails, check the published fingerprint
before changing the pin.

The tunnel runs as a background OpenSSH process. It needs the host to stay
awake. The [free tier](https://localhost.run/docs/free-tier) limits bandwidth
and rotates domain names. `deploy/demo url` reads the latest domain announced
by the provider from the private, ignored `deploy/.env.tunnel.log` and verifies
the login challenge before updating the saved address. An alive SSH process
alone does not mean an old domain still works. This does not preserve an old
URL or automatically reconnect a failed provider route. If the login check fails or a link expires,
run `deploy/demo hide`, then `deploy/demo fallback` again. Use
`deploy/demo hide` to stop sharing before moving the checkout, changing the
gateway or leaving the machine. `deploy/demo down` also closes this tunnel.
A Docker-only shutdown does not close host SSH processes.

The URL tracking and stale-socket cleanup have offline checks with synthetic
announcements: `ai-service/.venv/bin/python -m unittest discover -s deploy -p 'test_tunnel.py' -v`.

## Optional longer-lived address

[Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel) is a
beta option on the [free Personal plan](https://tailscale.com/pricing).
It provides a hostname tied to your device and network. Bandwidth limits
apply. It needs the Tailscale CLI, an authenticated device, HTTPS certificates,
MagicDNS and a policy allowing Funnel. Check the platform requirements for
your macOS client. Use only one sharing option at a time.

Set `DEMO_HOST` in `deploy/.env.demo` to your full device hostname ending in
`.ts.net`, without a scheme, path or port. Verify that the chosen port is free
in your existing Funnel configuration. Then use the
[Funnel CLI](https://tailscale.com/docs/reference/tailscale-cli/funnel).

```sh
deploy/demo hide
deploy/demo up
tailscale funnel status
tailscale funnel --bg --https=443 http://127.0.0.1:8787
tailscale funnel status
```

To stop this route, run
`tailscale funnel --https=443 http://127.0.0.1:8787 off`.
The Docker helper cannot stop a separate host-level Funnel.

## Optional PostHog dashboard

See [analytics setup and verification](analytics.md) for the eight dashboard insights.

Only the demo settings in `deploy/.env.demo` control this installation.
Set `DEMO_POSTHOG_API_KEY` to the project ingestion key and
`DEMO_POSTHOG_HOST` to its ingestion host, then run `deploy/demo up`.
An empty key disables collection. Only the frontend and backend receive
these two analytics settings. The repository's root `.env` is excluded.
Keep full Compose config dumps and container environment output private.

## Maintenance

- **Update** — Hide public access. Run `deploy/demo backup`, record the
  filename, then run `deploy/demo up` from the desired revision. Verify
  `deploy/demo check` before sharing again.
- **Stop** — `deploy/demo down` stops the app and any Quick Tunnel while
  keeping the database. Use `deploy/demo up` to return.
- **Back up** — `deploy/demo backup` saves a consistent snapshot for the
  grader. Add a guest name to back up that workspace. Each file in `backups/`
  uses AES-256-GCM, a fresh nonce and the login name as authenticated data.
  The snapshot size limit is 128 MiB. The helper uses the locked Python
  cryptography package locally. Keep a separate secure copy of
  `deploy/.env.backup-key` away from the encrypted files. Losing this key
  prevents restore. Anyone holding both the key and the file can read it.
- **Restore** — Hide public access first. Run
  `deploy/demo restore backups/grader-<timestamp>.agora` or
  `deploy/demo restore backups/visitor1-<timestamp>.agora visitor1`.
  The helper authenticates the snapshot, checks SQLite integrity and asks
  before replacing data. It backs up the current workspace before writing.
  Run `deploy/demo check` afterwards. The older `scripts/backup-db.sh` handles
  plain development databases only. Existing plain files remain unencrypted.
- **Rotate access** — End public access, run `deploy/demo down` and move the
  two private files to a secure location outside the repo. Run
  `deploy/demo init` again, reapply only the desired optional settings, then
  run `deploy/demo up`. Existing data stays in the persistent volume.
