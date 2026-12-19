# Oracle Cloud Ubuntu + Tailscale Deployment Guide

This guide deploys the University Planner stack on your **Oracle Cloud Ubuntu ARM64 (`aarch64`)** server while keeping **CasaOS on port 80 untouched** and exposing zero public ports.

## Prerequisites

- Ubuntu ARM64 server with Docker Engine & Docker Compose v2 installed
- CasaOS running on port 80 (left untouched)
- Ports `443` (Tailscale HTTPS), `3456` (localhost), and `3457` (localhost) free
- A free [Tailscale](https://tailscale.com/) account

---

## 1. Copy the Repository to Your Server

From your Ubuntu server, clone or copy this folder into a persistent location (for example `~/uni-planner`):

```bash
mkdir -p ~/uni-planner
cd ~/uni-planner
# Copy files here via git clone or scp from Windows
```

Make the shell scripts executable:

```bash
chmod +x scripts/init-host.sh scripts/backup.sh
```

---

## 2. Initialize Host Directories & `.env`

```bash
./scripts/init-host.sh
```

This script:
1. Creates `./data/db`, `./data/files`, and `./backups`
2. Sets `chown -R 1000:1000 ./data` (prevents Vikunja SQLite permission errors)
3. Generates `.env` from `.env.example` with random `VIKUNJA_JWT_SECRET` and `ICS_FEED_TOKEN`

---

## 3. Install & Configure Tailscale HTTPS

If Tailscale is not installed yet:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Check your server's MagicDNS hostname (e.g. `oracle-ubuntu.tail12345.ts.net`):

```bash
tailscale status
```

Enable **HTTPS Certificates** in the Tailscale Admin Console (`DNS -> HTTPS Certificates`), then configure **Tailscale Serve**:

```bash
sudo tailscale serve --bg http://127.0.0.1:3456
sudo tailscale serve --bg --set-path /calendar http://127.0.0.1:3457
```

Verify the routing table:

```bash
tailscale serve status
```

You should see:
- `/` proxying to `http://127.0.0.1:3456` (Vikunja)
- `/calendar` proxying to `http://127.0.0.1:3457` (ICS Bridge)

---

## 4. Update `.env` and Start the Stack

Edit `.env`:

```bash
nano .env
```

Update `VIKUNJA_PUBLIC_URL` to match your Tailscale HTTPS URL (keep the trailing slash):

```env
VIKUNJA_PUBLIC_URL=https://<server>.<tailnet>.ts.net/
VIKUNJA_ENABLE_REGISTRATION=true
TZ=Europe/Bratislava
```

Start both containers:

```bash
docker compose up -d
docker compose ps
```

Check health endpoints locally:

```bash
curl -s http://127.0.0.1:3456/api/v1/info | head -c 200
curl -s http://127.0.0.1:3457/health
```

---

## 5. Create Your Account, API Token & Lock Registration

1. Open `https://<server>.<tailnet>.ts.net/` in your browser (connected to Tailscale).
2. Register your personal Vikunja account.
3. Go to **Settings -> API Tokens -> Create a token**.
   - Grant read/write permissions for **Projects**, **Tasks**, **Labels**, **Views**, **Buckets**, and **Filters**.
   - Copy the generated token immediately.
4. Add the token to `.env` and disable further public sign-ups:

```env
VIKUNJA_API_TOKEN=<paste-your-token>
VIKUNJA_ENABLE_REGISTRATION=false
```

5. Restart the stack to apply the new `.env`:

```bash
docker compose up -d
```

---

## 6. Bootstrap the Balanced Uni Template

Run the idempotent bootstrap script (add `--seed-examples` if you want 4 dated sample tasks right away):

```bash
python3 scripts/bootstrap_uni.py \
  --url http://127.0.0.1:3456 \
  --token "$VIKUNJA_API_TOKEN" \
  --seed-examples
```

*(Tip: load `.env` first with `set -a; source .env; set +a` so `$VIKUNJA_API_TOKEN` and `$ICS_FEED_TOKEN` are available in your shell.)*

Test your live `.ics` feed URL:

```bash
set -a; source .env; set +a
echo "https://<server>.<tailnet>.ts.net/calendar/uni.ics?token=${ICS_FEED_TOKEN}"
curl -s "http://127.0.0.1:3457/uni.ics?token=${ICS_FEED_TOKEN}" | head -n 30
```

You should see `BEGIN:VCALENDAR`, `BEGIN:VEVENT`, and `BEGIN:VALARM` entries.

---

## 7. Schedule Daily Automated Backups

Test the backup script once manually:

```bash
./scripts/backup.sh
ls -lh backups/
```

Add a daily 03:30 cron job (`crontab -e`):

```cron
30 3 * * * cd /home/ubuntu/uni-planner && ./scripts/backup.sh >> ./backups/backup.log 2>&1
```

*(Adjust `/home/ubuntu/uni-planner` if you placed the repo elsewhere.)*

---

## 8. Upgrading Later

```bash
cd ~/uni-planner
docker compose pull && docker compose up -d
```

Because SQLite lives in `./data/db/vikunja.db`, upgrades preserve all tasks, projects, attachments, and settings.

---

## Optional: Copy-Paste Prompt for Your Ubuntu Cloud Agent

> Deploy the University Planner repo at `~/uni-planner`:
> 1. Run `chmod +x scripts/init-host.sh scripts/backup.sh && ./scripts/init-host.sh`.
> 2. Verify CasaOS on port 80 is untouched and ports 443, 3456, and 3457 are free.
> 3. Configure Tailscale Serve (`sudo tailscale serve --bg http://127.0.0.1:3456` and `sudo tailscale serve --bg --set-path /calendar http://127.0.0.1:3457`).
> 4. Set `VIKUNJA_PUBLIC_URL` in `.env` to `https://<tailnet-host>/` and run `docker compose up -d`.
> 5. Confirm `http://127.0.0.1:3456/api/v1/info`, `http://127.0.0.1:3457/health`, and `tailscale serve status` all succeed.
> 6. Add a daily cron entry at 03:30 running `./scripts/backup.sh`.
