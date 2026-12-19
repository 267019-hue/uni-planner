# University Planning Workflow

A direct, execution-first planning workflow built specifically for this **Vikunja + ICS Calendar Bridge + Fossify Calendar** stack. No rigid hourly time-blocking or Pomodoro timers — you stay flexible on *when* you work, while keeping strict accountability on *what* gets shipped.

---

## 1. Core Principle: Two Surfaces, One Source of Truth

| Surface | Role | What Lives Here |
|---|---|---|
| **Vikunja** (Laptop / Android PWA) | Active execution cockpit | All tasks, Kanban stages, Gantt timelines, and your **3-Target Hitlist** (`High Priority & Urgent`). |
| **Fossify Calendar** (Android via ICSx5) | Passive deadline radar | Only **unfinished tasks with a `due_date`** — auto-prefixed (`[Thesis]`, `[Project]`, `[Finals]`) with automatic advance alarms. |

### Exact Stack Mechanics to Remember

- **Undated tasks stay off Fossify Calendar.** Only tasks with `done = false` and a `due_date` are exported by `ics-bridge`.
- **`start_date` powers Gantt only.** Setting `start_date` → `due_date` reveals workload overlaps in Vikunja's Gantt view without adding extra clutter to Fossify.
- **Midnight vs. timed due dates:**
  - `00:00` (UTC or `Europe/Bratislava`) → **All-day banner** in Fossify (used for **weekly soft targets**).
  - Any specific time (e.g., `09:00`, `23:59`) → **1-hour timed event** in Fossify (used for **exams, hard submissions, and supervisor meetings**).
- **Automatic reminders (`VALARM`):**
  - `Finals & Exams` project *or* `Exam / Final` label → **7 days**, **1 day**, and **2 hours** before.
  - Everything else → **1 day** and **1 hour** before.
- **Done buckets remove calendar events.** Dragging a card into `Done`, `Exam Ready`, or `Submitted` sets `done = true` and removes it from Fossify on the next hourly ICSx5 sync.

---

## 2. Card Rules: Titles, Dates, Priorities & Labels

### Title Naming Convention (Short Prefix)

Because `ics-bridge` automatically prepends `[Thesis]`, `[Project]`, or `[Finals]` in Fossify Calendar, **do not repeat the project name in your Vikunja title**. Use a short chapter or course prefix + a concrete action:

| Project | Vikunja Title | Fossify Calendar Output |
|---|---|---|
| **Bachelor Thesis** | `Ch.2 · Draft Methodology §2.1` | `[Thesis] Ch.2 · Draft Methodology §2.1` |
| **Bachelor Thesis** | `Supervisor · Chapter 2 review` | `[Thesis] Supervisor · Chapter 2 review` |
| **Projects & Deadlines** | `DS · Submit Lab 3 + report PDF` | `[Project] DS · Submit Lab 3 + report PDF` |
| **Finals & Exams** | `ALGO · Final Exam` | `[Finals] ALGO · Final Exam` |
| **Finals & Exams** | `ALGO · 2024 & 2025 past exams` | *(Undated — stays off calendar)* |

### Dating Rules (Hard Deadlines + Weekly Soft Targets)

| Card Type | `start_date` | `due_date` | Labels | Shows on Fossify? |
|---|---|---|---|---|
| **Exam Anchor** | 2–3 weeks before exam | Exact exam date + time (e.g. `09:00`) | `Exam / Final`, `Hard Deadline` | Yes — timed event (7d / 1d / 2h alarms) |
| **Hard Submission / Meeting** | When work starts | Exact deadline / meeting time (e.g. `23:59`, `14:00`) | `Project` or `Thesis`, `Hard Deadline` | Yes — timed event (1d / 1h alarms) |
| **Weekly Soft Target** | Start of chunk | Midnight (`00:00`, all-day) | `Thesis` or `Project` *(no `Hard Deadline`)* | Yes — all-day banner (1d / 1h alarms) |
| **Exam Prep / Subtask / Backlog** | None | **None** | Optional `Quick Win` | No — Vikunja Kanban only |

> **Accountability rule for soft targets:** An all-day soft target on Fossify is a real commitment, not background decoration. If you miss one, you either close it the very next day or confront it explicitly in the weekly audit (split the card or lock a tighter date). Never leave dead past dates sitting untouched.

### Priority Scale (Mapped to `High Priority & Urgent`)

`High Priority & Urgent` filters `done = false && priority >= 4`. Keep it strictly honest:

- **`P5` (Urgent):** Imminent hard deadline, exam anchor, or non-negotiable deliverable this week.
- **`P4` (High):** Active **Weekly 3-Target Hitlist** slot.
- **`P3` (Medium — default):** Queued active work that is *not* in your current 3 slots.
- **`P1–P2` (Low):** Optional reading, polish, or distant backlog.

### Label Usage

- **`Exam / Final`** (`#ef4444`): Exam anchors (and any exam-related card outside `Finals & Exams` that needs 7d/1d/2h alarms).
- **`Hard Deadline`** (`#f97316`): Immovable university submission, exam, or supervisor meeting. Visually separates real walls from movable all-day soft targets.
- **`Thesis`** (`#8b5cf6`) & **`Project`** (`#3b82f6`): Fast visual identification inside cross-project filters (`Next 14 Days`, `High Priority & Urgent`).
- **`Quick Win`** (`#22c55e`): 15–30 minute mechanical tasks (citations, formatting, git tags, admin emails) used to stay productive when deep focus drops.

---

## 3. Board-by-Board Playbook

### Bachelor Thesis
Buckets: `Backlog` → `Research & Reading` ↔ `Writing & Code` → `Supervisor Review` → `Done`

- Break chapters into **1–2 week deliverables** with `start_date` + all-day `due_date` so Gantt shows how thesis work collides with course projects and finals.
- Keep separate cards for reading/analysis (`Research & Reading`) vs. drafting/implementation (`Writing & Code`) so you can match the card to your current focus without stalling.
- Move sent drafts immediately to `Supervisor Review` so waiting on feedback stays visible without clogging active writing.

### Finals & Exams (Anchor + Undated Prep Cards)
Buckets: `Not Started` → `Studying` → `Practice Exams` → `Exam Ready`

- **1 Pinned Exam Anchor per course:**
  - Timed `due_date`, `start_date` 2–3 weeks out, `P5`, labels `Exam / Final` + `Hard Deadline`.
  - **Keep this card out of `Exam Ready` until *after* you sit the exam.** Moving it to `Exam Ready` sets `done = true` and deletes the exam + reminders from Fossify Calendar on the next hourly ICSx5 sync.
- **2–4 Undated Prep Cards per course:**
  - Example: `ALGO · Lectures 1–5 summary`, `ALGO · Graph & DP drills`, `ALGO · 2024 & 2025 past exams`.
  - Leave `due_date` **empty** so they stay off Fossify Calendar and do not trigger duplicate 7-day exam alarms.
  - Drag prep cards freely across `Studying` → `Practice Exams` → `Exam Ready` as you clear each block.

### Projects & Deadlines
Buckets: `To Do` → `In Progress` → `Waiting / Blocked` → `Submitted`

- Give every graded deliverable a timed `due_date` + `Hard Deadline` (and `start_date` if it takes more than 2 days).
- Add all-day soft targets for intermediate checkpoints on larger team projects (e.g., `DS · Core RPC implementation ready`).
- Move anything stalled on teammates, TAs, or external feedback into `Waiting / Blocked` immediately so active `In Progress` reflects only work you can execute right now.

---

## 4. Day-to-Day Execution: Weekly 3-Target Hitlist

You do **not** plan every morning and you do **not** schedule hours. You live out of one saved filter: **`High Priority & Urgent`**.

### The 3 Active Slots

Keep **at most 3 active `P4/P5` targets** loaded in `High Priority & Urgent` at any time (excluding distant `P5` exam anchors more than 2 weeks out — keep those `P3` until their prep window opens, or scan past them):

1. **Slot 1 — Thesis (`P4`):** Current chapter or milestone deliverable (e.g., `Ch.2 · Draft Methodology §2.1`).
2. **Slot 2 — Project (`P4/P5`):** Closest graded lab or course deliverable (e.g., `DS · Submit Lab 3 + report PDF`).
3. **Slot 3 — Finals (`P4/P5`):** Most urgent exam prep chunk (e.g., `ALGO · 2024 & 2025 past exams`).

### Daily Loop

1. **Open `High Priority & Urgent`.** Ignore every backlog board.
2. **Attack whichever of the 3 slots you can push hardest right now.** Work until you hit a deliverable checkpoint or focus genuinely drops.
3. **If heavy focus runs dry, don't waste the hour:** grab a green `Quick Win` (formatting, citations, small bug fix, setup) or move a `Research & Reading` card forward.
4. **30-second session closeout:**
   - Update the card's Kanban bucket.
   - Write a **1-line next action** at the top of the card description (e.g., `Next: finish §2.1 evaluation table and verify citation [14]`) so restarting cold next time takes 5 seconds.
5. **Immediate slot refill:** The moment a Hitlist card hits `Done`, `Submitted`, or `Exam Ready`, promote the next highest-leverage card to `P4`.

---

## 5. Weekly Audit (10–15 Minutes, Once a Week)

Run this once a week (e.g., Sunday evening or Monday morning) to keep Vikunja, Gantt, and Fossify Calendar tightly aligned:

1. **Brain-dump new work:** Add new labs, supervisor notes, and exam dates into the right board using the short prefix format.
2. **Catch overdue & slipped targets (mandatory check):**
   - Because the default `Next 14 Days` filter checks `due_date >= now/d && due_date <= now+14d/d`, missed dates drop off that list.
   - Open Vikunja's built-in **Upcoming** view (or edit your `Next 14 Days` filter in Vikunja to `done = false && due_date <= now+14d/d`) so overdue tasks stay visible.
   - Resolve every slipped item on the spot: execute it first, split it into a smaller card, or set a tighter date.
3. **Scan `Next 14 Days` + Gantt:** Spot overlapping thesis, project, and exam ramps 1–2 weeks before they collide.
4. **Clear `Waiting / Blocked` & `Supervisor Review`:** Ping teammates, TAs, or your supervisor for anything stuck longer than 48 hours.
5. **Reload the 3-Target Hitlist:** Set `P4`/`P5` on your 3 targets for the week and confirm their all-day soft targets / hard deadlines so Fossify Calendar matches your actual plan.

---

## 6. Crunch Mode Shifts (Final 2–3 Weeks)

When deadlines compress, don't change tools — just **reallocate the 3 Hitlist slots**:

- **Finals Crunch:** Switch slots to **2 Finals + 1 Thesis/Project** (or **3 Finals** once course projects are submitted). Freeze non-urgent thesis reading in `Backlog`.
- **Thesis Submission Sprint:** Switch slots to **2 Thesis + 1 Finals/Maintenance**. Use tighter 2–3 day all-day soft targets on Fossify so daily pressure stays high, and keep a 3–5 day buffer before the `Hard Deadline` for supervisor edits, formatting, and submission checks.

---

## 7. Quick Cheat Sheet

| Need | Where to Look |
|---|---|
| "What should I work on right now?" | Saved filter **`High Priority & Urgent`** (your 3 active slots) |
| "What's due in the next two weeks?" | Saved filter **`Next 14 Days (Deadlines & Finals)`** |
| "Did anything slip past its due date?" | Vikunja **Upcoming** view *(or filter `done = false && due_date <= now+14d/d`)* |
| "Do my thesis and finals collide next month?" | Project **Gantt** view (`start_date` → `due_date`) |
| "What's on my calendar & when are alarms?" | **Fossify Calendar** on Android (hourly ICSx5 sync) |
