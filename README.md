# University Planner Stack

A lightweight, self-hosted **University Planner** built for tracking **bachelor thesis milestones, project deadlines, and finals** without forced hourly time-blocking. Designed for an **Oracle Cloud Ubuntu ARM64 (`aarch64`)** server accessed privately over **Tailscale HTTPS** from your Windows laptop and Android phone.

## What's Inside

- **Vikunja (`vikunja/vikunja`)** — Official multi-arch Docker image (`linux/arm64` + SQLite) providing Kanban boards, Gantt timelines, task lists, and Upcoming Deadlines.
- **ICS Calendar Bridge (`ics-bridge/`)** — Zero-dependency Python microservice converting dated Vikunja tasks into a live RFC 5545 `.ics` feed with smart `VALARM` reminders:
  - Regular deadlines/projects/thesis: **1 day before** (`-P1D`) and **1 hour before** (`-PT1H`)
  - `Finals & Exams` or `Exam / Final` labeled tasks: **7 days before** (`-P7D`), **1 day before** (`-P1D`), and **2 hours before** (`-PT2H`)
- **Balanced Uni Bootstrap (`scripts/bootstrap_uni.py`)** — Idempotent script that provisions:
  - Projects & Kanban buckets: `Bachelor Thesis`, `Finals & Exams`, `Projects & Deadlines`
  - Labels: `Exam / Final`, `Hard Deadline`, `Thesis`, `Project`, `Quick Win`
  - Saved filters: `Next 14 Days (Deadlines & Finals)`, `High Priority & Urgent`
  - Optional `--seed-examples` with 4 sample dated tasks
- **Safe Backups (`scripts/backup.sh`)** — Online SQLite snapshot + attachments archive with 14-day retention pruning.

## Security Defaults

Both services bind strictly to localhost on the host:
- Vikunja: `127.0.0.1:3456`
- ICS Bridge: `127.0.0.1:3457`

**CasaOS on port 80 stays untouched**, and zero public firewall ports need to be opened. All remote traffic flows over **Tailscale Serve HTTPS** (`https://<server>.<tailnet>.ts.net`).

## Repository Layout

```text
plans/
├── .env.example                  # Configuration template
├── .gitignore
├── docker-compose.yml            # Vikunja + ICS Bridge stack
├── ics-bridge/                   # Python stdlib ICS feed service + tests
├── scripts/
│   ├── init-host.sh              # Creates ./data (UID 1000) & generates .env
│   ├── bootstrap_uni.py          # Idempotent Balanced Uni Template setup
│   ├── backup.sh                 # Daily SQLite + files backup script
│   └── tests/test_bootstrap.py   # Mocked API idempotency tests
└── docs/
    ├── UBUNTU_TAILSCALE_SETUP.md # Oracle Cloud Ubuntu + Tailscale deploy guide
    ├── ANDROID_SETUP.md          # Vikunja PWA + Fossify Calendar + ICSx5 guide
    └── WORKFLOW.md               # Personalized daily/weekly university workflow
```

## Quick Local Test (Windows)

Run the unit tests:

```powershell
python -m unittest discover -s ics-bridge/tests -v
python -m unittest discover -s scripts/tests -v
```

Validate Compose config:

```powershell
docker compose config
```

## Guides & Workflow

- **Server setup (Oracle Cloud Ubuntu + Tailscale):** [docs/UBUNTU_TAILSCALE_SETUP.md](docs/UBUNTU_TAILSCALE_SETUP.md)
- **Android setup (Vikunja PWA + Fossify Calendar + ICSx5):** [docs/ANDROID_SETUP.md](docs/ANDROID_SETUP.md)
- **Daily & weekly planning workflow:** [docs/WORKFLOW.md](docs/WORKFLOW.md)

## Workflow Snapshot

1. **Work out of `High Priority & Urgent`** — keep **3 active `P4/P5` targets** loaded (Thesis, Project, Finals) and ignore backlog noise.
2. **Pin Exam Anchors, keep prep undated** — timed exam cards stay open on Fossify Calendar (7d/1d/2h alarms) while undated prep cards move freely to `Exam Ready`.
3. **Separate hard walls from soft targets** — timed `Hard Deadline` cards vs. all-day weekly soft targets (`start_date` → `due_date` for Gantt visibility).
4. **Run a 10–15 min weekly audit** — catch slipped dates, scan `Next 14 Days` + Gantt collisions, chase `Waiting / Blocked`, and reload your 3 slots.
