# Share a protected Agora Mind demo

The demo runs on your own computer. Use this password-protected installation for a single grader or presenter. It does not implement the multi-user ownership proposed in the original project plan. Docker Compose builds the same three app
images used for development. The separate project `agora-demo` has its own
SQLite volume, `agora-demo_demo-data`. It starts with synthetic examples.
The offline Pydantic AI models need no API key. The demo caps them at
500 runs per UTC day per process. Restarting the AI container resets the count. There is no cloud VM bill.
The computer must stay awake with Docker running.

**Everyone with the password shares this one workspace.** Use fictional
negotiations only. Anyone signed in can see and change the same drafts, tries
and profile. Use the disposable `agora-e2e` stack for automated checks and
practice records, and keep real negotiations on the private installation.

## Start privately

Use Python 3.9+ and Docker with a recent Compose plugin supporting `!override`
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
on a simulated insecure tunnel request and 101 upgrades on authenticated
WebSocket handshakes with local and simulated HTTPS origins. These checks
create no records.

## Share over HTTPS for a class session

```sh
deploy/demo share
deploy/demo url
```

`share` first checks local access controls, then starts a
[Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).
Both commands wait for a Basic authentication challenge over public HTTPS
before printing the address. They send no credentials to the public address.
A registered tunnel alone does not prove DNS works. If the check fails, the
tunnel may still be active. Run `deploy/demo hide` to close it. For a 429,
wait before requesting another tunnel. For a DNS error, retry `deploy/demo url`
after propagation. Avoid sharing a URL until it passes the check.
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
- **Back up** — `deploy/demo backup` uses the running backend's SQLite
  backup API. Store the resulting `backups/app-<UTC time>.db` privately.
  Keep a separate copy and label which stack it came from.
- **Roll back** — From the previous known-good checkout, run
  `deploy/demo up` with the same private settings. If restoring data is
  necessary, first back up the current demo. Run
  `deploy/demo restore backups/app-<UTC time>.db` with the recorded **demo**
  backup only. Verify the target project and filename before confirming
  replacement. Run `deploy/demo check` afterwards.
- **Rotate access** — End public access, run `deploy/demo down` and move the
  two private files to a secure location outside the repo. Run
  `deploy/demo init` again, reapply only the desired optional settings, then
  run `deploy/demo up`. Existing data stays in the persistent volume.
