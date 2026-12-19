# Android Setup Guide (Vikunja PWA + Fossify Calendar + ICSx5)

Connect your Android phone to your private University Planner over Tailscale with a clean home-screen app for Kanban/Gantt and native calendar reminders.

---

## 1. Install Tailscale on Android

1. Install **Tailscale** from Google Play or F-Droid.
2. Sign in with the same account used on your Ubuntu server.
3. Toggle the VPN **On**.
4. Verify your phone can reach `https://<server>.<tailnet>.ts.net/` in Chrome.

---

## 2. Add Vikunja as an App (PWA)

1. Open `https://<server>.<tailnet>.ts.net/` in **Chrome** (or Brave/Firefox).
2. Log in to your Vikunja account.
3. Tap the **three-dot menu** → **Add to Home screen** (or **Install app**).
4. Launch **Vikunja** from your home screen — it opens fullscreen with full access to your **Bachelor Thesis**, **Finals & Exams**, and **Projects & Deadlines** Kanban boards, Gantt timelines, and saved filters.

---

## 3. Subscribe to Deadlines in Fossify Calendar (via ICSx5)

Android does not subscribe to `.ics` URLs natively, so **ICSx5** acts as the lightweight open-source sync adapter between your server and **Fossify Calendar**.

1. Install both apps (from **F-Droid** — free & open-source — or Google Play):
   - **Fossify Calendar**
   - **ICSx5**
2. Copy your private feed URL from your server's `.env`:
   ```text
   https://<server>.<tailnet>.ts.net/calendar/uni.ics?token=<ICS_FEED_TOKEN>
   ```
3. Open **ICSx5**:
   - Tap **`+`** (Add calendar).
   - Paste your `uni.ics?token=...` URL.
   - Leave username/password blank (authentication is in the URL token).
   - Name it **Uni Deadlines** and pick an accent color.
   - Save and trigger an initial sync.
4. Set sync interval in **ICSx5 -> Settings**:
   - Choose **Every hour** or **Every 4 hours** (plus allow background sync / disable battery optimization for ICSx5 if Android delays updates).
5. Open **Fossify Calendar**:
   - Tap **Settings -> Manage synced calendars** (or the calendar filter icon).
   - Enable **Uni Deadlines**.
   - Your dated thesis milestones, project deadlines, and exams now appear on the monthly grid with automatic advance reminders:
     - **Regular deadlines:** 1 day before & 1 hour before
     - **Finals & Exams:** 7 days before, 1 day before & 2 hours before

---

## Troubleshooting

- **Sync fails on mobile data:** Make sure the **Tailscale** VPN toggle is enabled on your phone.
- **Feed returns `401 Unauthorized`:** Double-check the `?token=` query parameter matches `ICS_FEED_TOKEN` in `.env` on the server.
- **Feed returns `503 Service Unavailable`:** `VIKUNJA_API_TOKEN` has not been set in `.env` yet (see step 5 in [UBUNTU_TAILSCALE_SETUP.md](UBUNTU_TAILSCALE_SETUP.md)).
- **Rescheduled task appears twice:** Pull to refresh in ICSx5; events use stable UIDs (`vikunja-task-<id>@uni-planner`) so updates replace the old time cleanly.
