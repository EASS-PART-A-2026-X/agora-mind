# Share a protected Agora Mind demo

The demo runs on your own computer. The grader and up to four invited
accounts each get a dedicated Streamlit process, backend and SQLite volume
in the `agora-demo` Compose project. The original grader data stays in
`agora-demo_demo-data`. New guest volumes start with synthetic examples.
The offline Pydantic AI models need no API key. The demo caps them at
500 runs per UTC day per process. Restarting the AI container resets the count. There is no cloud VM bill.
The computer must stay awake with Docker running.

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
and rotates domain names. If the login check fails or a link expires,
run `deploy/demo hide`, then `deploy/demo fallback` again. Use
`deploy/demo hide` to stop sharing before moving the checkout, changing the
gateway or leaving the machine. `deploy/demo down` also closes this tunnel.
A Docker-only shutdown does not close host SSH processes.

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
