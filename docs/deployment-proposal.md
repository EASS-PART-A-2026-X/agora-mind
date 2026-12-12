# Free deployment: proposal (WO-11)

Research only, checked on 4 Dec 2026. Nothing is deployed and no code is
changed. Free tiers change often: check each offer page again before you sign
up.

## What the deployment must do

- Run all three services with Docker Compose, the same architecture the grader
  reads in the README. Only the backend has data (SQLite on the
  `backend-data` volume).
- Expose only the frontend, through Caddy: HTTPS, websockets for Streamlit,
  and `basic_auth` with a bcrypt hash kept in the server's `.env`. The backend
  and ai-service have no published ports.
- Set `AI_DAILY_REQUEST_LIMIT` (for example `200`) next to the real
  `AI_MODEL` and its key.
- Let GitHub Actions build the images and push them to GHCR, so the small VM
  only pulls them.
- Use `restart: unless-stopped` on every service, keep the data volume, and
  have a backup command (`scripts/backup-db.sh`, WO-12).

The app is single-user and holds one person's practice data, so the password
is required, not optional.

## The options (at most 3)

| | Azure for Students | Oracle Cloud Always Free | Google Cloud free tier |
|---|---|---|---|
| Needs a credit card? | **No**: verified with your university email | **Yes** (a hold may be placed; prepaid and virtual cards are refused) | **Yes** (a payment method) |
| Runs Compose as-is? | Yes (Ubuntu VM with Docker) | Yes, but the free VM is **ARM** (A1), so the images must be built for `linux/arm64` | Yes (Ubuntu VM with Docker) |
| Persistent disk for SQLite? | Yes (managed OS disk; a Docker volume on it) | Yes (boot volume, up to 200 GB free) | Yes (30 GB standard disk) |
| Sleeps when idle? | No (a VM runs until you stop it) | No, but Oracle may reclaim idle Always Free instances | No |
| HTTPS | Caddy + Let's Encrypt on the free DNS name `<label>.<region>.cloudapp.azure.com` | Caddy + Let's Encrypt (needs a hostname: a free DNS name such as DuckDNS) | Caddy + Let's Encrypt (needs a hostname: DuckDNS or similar) |
| RAM | B1s or B2ats v2: **1 GiB** (add 2 GB swap) | **Up to 24 GB** (4 OCPU A1) | e2-micro: **1 GB** (add swap; US regions only) |
| How long it stays free | 12 months of free VM hours, plus student credit (the page says $100; check it) | No end date | No end date (the e2-micro free tier) |
| Main risk | Ends when the credit or the 12 months run out; one account per person | Card needed; "out of capacity" for A1 is common; ARM images | Card needed; 1 GB and a shared CPU is slow for three Python services |

Render's free tier is out (no Compose, no persistent disk on free web
services, it sleeps), as the work order says.

Memory estimate for the stack: Streamlit about 150–250 MB, the backend about
80 MB, the ai-service with Pydantic AI about 150 MB, and Caddy about 30 MB.
That fits in 1 GiB with 2 GB of swap for the peak while containers start.

## Recommendation: Azure for Students

It is the only option that needs no credit card, it runs the Compose file
unchanged on x86 (no ARM builds), and the free DNS name lets Caddy get a real
HTTPS certificate with no domain to buy. The course needs it for a semester,
which is inside the 12 months. Oracle is the fallback if more RAM is ever
needed and a card is available.

## Free model provider for AI_MODEL

Google Gemini API, free tier (a key from Google AI Studio):
`AI_MODEL=google:<a current Flash model id>` with `GOOGLE_API_KEY` in the
server's `.env`.

- **Training on prompts:** yes. Google's Gemini API terms treat the free quota
  as an "Unpaid Service": prompts and responses may be used to improve
  Google's products (users in the EEA, Switzerland and the UK get the
  paid-service data terms even on the free quota). Israel is outside those
  regions, so assume your prompts may be used for training.
  - This is acceptable only because the app sends synthetic practice data and
    no personal data.
  - The README and the demo should say so.
  - Never type real salary data into the deployed app.
- Use `google:` (not `google-gla:`, which Lecture 6 says pydantic-ai 2.x
  rejects).
- The free quota has per-minute and per-day limits. A 429 from Google becomes
  a 500 "AI provider failed" in the ai-service, which becomes a scripted reply
  or a 503 for feedback. `AI_DAILY_REQUEST_LIMIT` keeps our own count well
  under the free quota.

## Images from GHCR

- `publish.yml` runs on a `v*` tag or by hand. It builds `backend`,
  `ai-service` and `frontend`, and pushes them to
  `ghcr.io/<org>/agora-mind-<service>:<tag>`. `permissions: packages: write`
  goes in that job only.
- If the course organisation blocks packages (organisation settings →
  Packages), there are two ways out:
  1. Push to your personal namespace (`ghcr.io/<your-user>/…`) with a
     `GHCR_TOKEN` secret (a fine-grained PAT with `write:packages`). The
     server pulls with a read-only token.
  2. As a last resort, build on the VM (`docker compose build`). That is slow
     on 1 GiB, so add swap first.
- If the packages are private, the server runs `docker login ghcr.io` once
  with a read-only token. Store it on the server, never in the repository.

## Runbook (to do after you approve; this is the follow-up work order)

1. **Account.** Sign up for Azure for Students with the university email. No
   card is needed.
2. **VM.** In the portal, create a virtual machine:
   - Ubuntu 24.04 LTS, size B2ats v2 or B1s (both listed as free), in a
     region near you.
   - SSH key authentication.
   - Inbound ports 22, 80 and 443 only.
   - Set a DNS name label on the public IP, which gives you
     `<label>.<region>.cloudapp.azure.com`.
3. **Swap and Docker.** SSH in, then run:
   ```bash
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
   sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   curl -fsSL https://get.docker.com | sudo sh && sudo usermod -aG docker $USER
   ```
4. **Code on the server.** Only the Compose files and `deploy/` are needed:
   ```bash
   git clone <repo> agora-mind && cd agora-mind
   ```
5. **Server `.env`.** Run `chmod 600 .env`; it is never committed. It holds:
   - `AI_MODEL=google:<model-id>` and `GOOGLE_API_KEY=…`
   - `AI_DAILY_REQUEST_LIMIT=200`
   - `POSTHOG_API_KEY=…` (optional)
   - `SITE_ADDRESS=<label>.<region>.cloudapp.azure.com`
   - `BASIC_AUTH_USER=grader`
   - `BASIC_AUTH_HASH=…`, made with
     `docker run --rm caddy:2 caddy hash-password` (type the password; only
     the hash goes in `.env`, and it can't be turned back into the password).
6. **Start.** Run:
   ```bash
   docker compose -f compose.yaml -f deploy/compose.prod.yaml pull
   docker compose -f compose.yaml -f deploy/compose.prod.yaml up -d --wait
   ```
   `compose.prod.yaml` swaps each `build:` for its GHCR `image:`, adds
   `restart: unless-stopped`, removes the backend's and frontend's published
   ports (`ports: !reset []`), and adds a `caddy` service on 80 and 443 with
   its own volumes for certificates.
7. **Check.**
   - `https://<label>…` asks for the password and then shows the app.
   - `curl -I http://<ip>:8000` fails, because the backend is not published.
   - A round in the app has no "scripted" caption, so the AI answered.
8. **Backup.** Run `scripts/backup-db.sh` (WO-12) on the server, for example
   daily from cron, and copy the file off the VM now and then
   (`scp`).
9. **Update.** Push a new tag, wait for `publish.yml`, then run `pull` and
   `up -d --wait` again. To roll back, set the previous tag in the server's
   `.env` and run `up -d` again.
10. **Grader access.** Send the lecturer the URL, the user name and the
    password in a private message, never in the repository.

## What I need from you before the follow-up

- Approve Azure for Students, or pick another option.
- Say whether the course organisation allows GHCR packages, or say to use
  your personal namespace.
