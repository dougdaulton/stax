# Stax — Product & Technical Specification

**Version:** 0.1 (pre-build) · **Date:** 2026-06-11 · **Owner:** Doug
**Repo:** https://github.com/Tortu-Apps/stax.git · **Target host:** DigitalOcean droplet (low volume)

---

## 1. What Stax Is

A PWA task manager for household/property work. Doug keeps a private master list of everything that needs doing. Items can be assigned — with a dollar value — to individuals or teams (neighborhood kids, regular workers). Workers install the PWA on their phones, see only their own lists, and check off work. At end of day Stax produces an accounting per worker, lets Doug pay with one tap (Venmo/PayPal/Cash App deep links, Zelle copy-assist, or logged cash), and notifies the worker via pre-filled iMessage/SMS or automated email. A built-in roadmap lets all users vote features up or down.

### Core principles
- **Owner's list is private.** Assignment creates a copy/link on the worker's list; the master list is never visible to others.
- **Pre-fill, human taps send.** Payments and texts open the native app pre-populated; the user confirms. Stax never stores banking credentials. Records are written when the user confirms back in Stax.
- **Low ops.** One droplet, one Docker Compose stack, one Postgres. No Kubernetes, no queues unless needed.

---

## 2. Tech Stack

| Layer | Choice | Notes |
|---|---|---|
| Framework | **Next.js 15 (App Router)** | One app: React UI + API route handlers |
| Language | TypeScript end-to-end | |
| DB | **PostgreSQL 16** + **Drizzle ORM** | Migrations via drizzle-kit |
| Auth | **Auth.js (NextAuth v5)** | Google OAuth **and** email magic links |
| Styling | Tailwind CSS + shadcn/ui | Mobile-first |
| PWA | `@serwist/next` service worker | Offline cache, installable, Web Push |
| Push | Web Push (VAPID) | Free, no Firebase dependency |
| Email | Resend (or SMTP/SES) | Magic links, daily summaries, receipts |
| Google Tasks | Google Tasks API, one-way push | Per-user OAuth grant with `tasks` scope |
| Deploy | Docker Compose on DO droplet, Caddy reverse proxy (auto-HTTPS) | 1 GB droplet is plenty |
| Backups | Nightly `pg_dump` → DO Spaces | Cron in compose |

---

## 3. Roles & Access

| Role | Capabilities |
|---|---|
| **Owner** (Doug) | Everything: master list, create lists/teams, invite users, assign, set $ values, pay, settings, roadmap admin |
| **Worker** | Sees own assigned lists (and team lists they belong to), marks progress/done, adds notes/photos, sees own earnings ledger, votes on roadmap |
| **Team** | A named group (e.g., "Yard Crew"). Tasks assigned to a team appear for all members; any member can claim/complete. Payment splits are set at assignment (even split or per-person amounts). |

Invites: Owner enters name + phone and/or email + preferred payment method. Stax sends a magic-link invite (email automatically; text via pre-filled SMS from Doug's phone). First open → install PWA prompt → optionally link Google for sign-in/Tasks sync.

---

## 4. Data Model

```
users          id, name, email, phone, role(owner|worker), avatar_url,
               payment_method(venmo|paypal|cashapp|zelle|cash),
               payment_handle,            -- @venmo-handle, paypal.me name, $cashtag, zelle email/phone
               notify_pref(sms|email|both), google_tasks_enabled, created_at

lists          id, name, type(master|personal|team), owner_user_id, team_id?, created_at
               -- exactly one master list (Doug's, private); one personal list per worker

teams          id, name, created_at
team_members   team_id, user_id

tasks          id, list_id, title, notes, category, priority(p1|p2|p3),
               status(backlog|assigned|in_progress|done|verified|paid),
               value_cents, currency, due_date, recurrence(rrule?),
               source_task_id?,           -- link back to master-list item when assigned out
               assigned_to_user_id?, assigned_team_id?, photo_urls[],
               completed_at, verified_at, created_by, created_at, updated_at

tags           id, name, color
task_tags      task_id, tag_id

payments       id, payer_id, payee_id, amount_cents,
               method(venmo|paypal|cashapp|zelle|cash),
               status(pending|sent|confirmed), external_note,
               covers_task_ids[], paid_at, created_at

day_sheets     id, user_id, date, task_ids[], total_cents,
               status(open|sent|paid), sent_via(sms|email), sent_at
               -- the "end-of-day accounting" artifact

roadmap_items  id, title, description, status(proposed|planned|building|shipped|declined),
               created_by, created_at
roadmap_votes  roadmap_item_id, user_id, vote(+1|-1)        -- one vote per user per item

work_blocks    id, owner_id, assignee_user_id?, assignee_team_id?, date,
               start_time, end_time, task_ids[], message,
               status(proposed|accepted|declined|completed),
               responded_at, gcal_event_id_owner, gcal_event_id_worker, created_at

google_sync    user_id, google_tasklist_id, google_calendar_connected,
               refresh_token(encrypted), last_synced_at
sync_map       task_id, google_task_id

push_subs      id, user_id, endpoint, keys_p256dh, keys_auth
invites        id, email?, phone?, token, role, invited_by, expires_at, accepted_at
audit_log      id, actor_id, action, entity, entity_id, meta_json, created_at
```

Money is integer cents. All deletes soft where it matters (tasks, payments).

---

## 5. Features

### 5.1 Master list (Owner)
- Quick-add with natural parsing: "Clean gutters @yard !p1 $40 #fall-prep" → category, priority, value, tag.
- Views: by priority, category, tag, status; search; "needs assignment" filter.
- Priority assist: simple score = priority weight + age + due-date proximity, surfaced as a suggested order (no ML, just transparent rules).
- Recurring tasks (weekly mowing, etc.) via RRULE.

### 5.2 Assignment
- From any master item: **Assign →** pick person or team, set/confirm $ value, optional due date and instructions, optional "photo required on completion."
- Item appears on assignee's list; master item shows linked status (assigned/in-progress/done) without exposing the rest of the master list.
- Unassign/reassign returns or moves it; history kept in audit log.

### 5.3 Worker experience (the phone PWA)
- Home = today's list: what's assigned, what each pays, due dates.
- Tap to start (in_progress) → tap to complete (done), optional note + photo.
- Earnings tab: pending vs. paid, lifetime totals.
- Offline-capable: list cached; completions queue and sync when back online.
- Push notification on new assignment / payment received.

### 5.4 End-of-day accounting & verification
- "Day Sheet" auto-builds per worker from tasks completed that day: line items + values + total.
- Owner review screen: verify each item (spot-check photos), adjust/dispute if needed → mark verified.
- One tap from a verified day sheet → **Pay** flow.

### 5.5 Payments (pre-fill pattern — no stored credentials)
| Method | Mechanism | UX |
|---|---|---|
| **Venmo** | Deep link `venmo://paycharge?txn=pay&recipients={handle}&amount={amt}&note={note}` with `https://venmo.com/...` universal-link fallback | Opens Venmo pre-filled; Doug taps Pay; returns to Stax → "Did it send?" → confirm → ledger updated |
| **PayPal** | `https://paypal.me/{name}/{amount}` | Same confirm-back pattern |
| **Cash App** | `https://cash.app/${cashtag}/{amount}` | Same |
| **Zelle** | No API/deep link exists; bank apps (incl. Navy Federal) don't support pre-filled payment links. Stax shows payee's Zelle handle, copies amount + note to clipboard, and offers an "Open my bank app" button (configurable per owner, e.g. Navy Federal) | Manual paste; confirm in Stax. Recipient's bank is irrelevant — Zelle delivers to their registered phone/email at any member bank |
| **Cash** | "Paid in cash" button | Logged instantly |

- Payment note auto-composed: "Stax: Mowing, Gutters — 6/11 — $55".
- Confirming creates a `payments` row, flips tasks to **paid**, closes the day sheet, notifies the worker ("You got paid $55 via Venmo ✓").
- Ledger views: per person, per period, unpaid balances, CSV export (year-end / tax).

### 5.6 Notifications
- **To workers:** Web Push (new assignment, payment) + email. SMS for invite links sent as pre-filled `sms:` from Doug's phone.
- **To Doug:** evening digest ("3 tasks completed today, $55 pending — review day sheet").
- **Day sheet delivery:** `sms:{phone}?body={summary}` opens Messages pre-written (iMessage where available) — Doug taps send. Email version sends automatically. (Programmatic iMessage isn't possible; automated SMS via Twilio is a roadmap item.)

### 5.7 Google Tasks sync (one-way push, v1)
- Worker opts in → OAuth consent with `https://www.googleapis.com/auth/tasks` scope → Stax creates a "Stax" tasklist in their Google account.
- New assignment → pushed as Google Task (title, notes incl. $ value, due date). Completed/unassigned in Stax → marked complete/removed in Google.
- Sync is fire-and-forget with retry; `sync_map` keeps IDs paired. Two-way sync (complete in Google → completes in Stax, via polling) is a seeded roadmap item.

### 5.8 Task media & questions (two-way)
- **Assigner → worker:** attach photos/videos to any task at creation or assignment ("the rake is in this corner of the shed, here's what the finished bed should look like").
- **Worker → assigner:** proof-of-completion photos/videos on completion (required if the task is flagged `photo_required`), plus a per-task comment thread for questions both directions ("is this the right mulch?"), with optional media attached to comments. Unread-comment badge + push notification.
- Media stored on the droplet under an uploads volume (served via authenticated route); videos capped (~90s / 100 MB) with client-side compression; thumbnails generated server-side (sharp). Migration path to DO Spaces if storage grows — roadmap item.
- Verification screen shows instruction media side-by-side with proof media.

### 5.9 Work blocks & Google Calendar scheduling
- Owner builds a **Work Block**: pick a date + time window, drag tasks into it, add a note ("Want to knock these out Saturday morning"), pick the person/team → **Send proposal**.
- Worker gets a push/email: sees the block, the task list, and total $ value → **Accept** or **Decline** (with optional message).
- On accept: tasks are assigned (if not already), and a calendar event is created via the Google Calendar API on the Owner's calendar and on the worker's (if they've connected Google), with the task list + values in the event description and a link back to Stax.
- Changes propagate: block edited/canceled → event updated/removed on both calendars; block completed → event title prefixed "✓".
- Workers without Google still get the block in-app plus an .ics attachment in the email (works with Apple Calendar).
- OAuth scopes: adds `calendar.events` alongside the Tasks scope (single consent screen).

### 5.9 Roadmap with voting
- `/roadmap`: all users see items by status; each votes ▲/▼ once per item (changeable). Workers can propose items; Owner moderates and sets status.
- Sorted by net votes within status. Pre-seeded items in §8.

### 5.10 Switchable view manager
- Every signed-in user gets a view switcher (Auto / Phone / iPad / Desktop) in the app shell, persisted in localStorage.
- **Auto** picks a layout from screen width; manual modes force it: Phone = single column + bottom tab bar, iPad = compact sidebar + wider content, Desktop = full sidebar + multi-column.
- Lets Doug preview exactly what a worker sees on their phone from his desktop browser.

### 5.11 PWA requirements
- Installable (manifest, icons, splash), 100 % of worker flows usable offline-first with background sync for mutations.
- iOS Safari quirks handled: push requires the app to be installed to Home Screen (iOS 16.4+); deep links tested from standalone mode.

---

## 5B. Task-Type Model (v2 — supersedes the flat task model)

Every task gets a `kind`. Same engine underneath (lists, assignment, media, comments, payments), different visibility and flow per kind:

| Kind | Who sees it | Flow | Money |
|---|---|---|---|
| **Chore** | Family circle only (built-in "Family" team: Doug, wife, kids) | Recurring (litter, dishes). Auto-appears on each rotation; check off; optional verification. Writes recurring events/tasks into the member's Google Calendar; completion clears it. | Optional allowance value, accrues to a tally |
| **Opportunity** | Family circle (per-item audience widening later) | One-off development tasks ("read this book — $20"). Self-completed with verification loop (proof + owner sign-off). | Fixed value, paid like work |
| **Work** | Nobody until assigned | Master-queue tasks (current model): direct-assign to a person, or batched into a **Work Day**. | Per-task value |
| **Project** | Owner + wife (+ invited) | Internal multi-step efforts with **dependencies** (this-before-that), not priorities. | Usually none |
| **Pool** | All workers | Open board with loose deadlines. Worker claims one or more ("I've got 3 hours") with a message → owner approves/declines → becomes assigned work. | Per-task value |

**Work Days** (extends work blocks): block a date + window, stack prioritized tasks into it, invite multiple people. Each invitee accepts, declines, or **counter-proposes another day/time**; if everyone declines, owner reschedules with one tap. On acceptance the day lands on everyone's Google Calendar. Weather overlay (Open-Meteo, free/no-key) flags rain on upcoming work days and suggests shifting the start — roadmap.

**Badges & attention** (shipped): OS icon badge via the W3C Badging API on the installed PWA + red count dots in the nav. Workers: unstarted assignments + unread comments; owner: completed-awaiting-review + unread comments. Counts ride on every push so the icon updates while the app is closed; notification taps deep-link to the job.

**Paste-to-import** (owner): paste any raw text list (e.g. texted by wife) into an import box — each line becomes a backlog task via the quick-add parser (tokens like $20 or !p1 still work mid-line); preview before commit; then triage each into a kind/assignment.

## 6. API Surface (route handlers, all JSON, session-auth)

```
POST /api/auth/*                    Auth.js (Google OAuth, magic link)
GET/POST/PATCH/DELETE /api/tasks    + /api/tasks/:id/assign | complete | verify
GET/POST /api/lists                 GET /api/lists/:id/tasks
GET/POST /api/teams                 POST /api/teams/:id/members
POST /api/invites                   POST /api/invites/accept
GET  /api/day-sheets?date=&user=    POST /api/day-sheets/:id/send | pay
POST /api/payments                  GET /api/payments?user=&period=
GET/POST /api/roadmap               POST /api/roadmap/:id/vote
GET/POST /api/work-blocks           POST /api/work-blocks/:id/respond   (accept|decline)
POST /api/google/connect | sync     POST /api/push/subscribe
GET  /api/export/payments.csv
```

Authorization enforced server-side per row (workers only ever query their own lists/ledger). Zod validation on every handler.

---

## 7. Security & Privacy
- Master list rows never serialized to non-owner sessions (enforced in query layer, not just UI).
- Google refresh tokens encrypted at rest (AES-256-GCM, key in env).
- Magic-link tokens single-use, 15-min expiry. Invite tokens 7-day expiry.
- Rate limiting on auth + invite endpoints. HTTPS only (Caddy). Secure/HttpOnly/SameSite cookies. CSRF via Auth.js.
- Many workers may be minors: collect only name + contact + payment handle; no DOB, no SSN; photos limited to task evidence; data deletable on request.
- Audit log on assignment, verification, payment.

---

## 8. Roadmap — Pre-seeded Voting Items

| # | Item | Why |
|---|---|---|
| 1 | **Two-way Google Tasks sync** | Complete in Google Tasks → completes in Stax |
| 2 | **Automated SMS via Twilio** | True hands-off day-sheet texts (~$0.01/msg) |
| 3 | **PayPal Payouts integration** | Fully automated payouts (business acct + KYC) |
| 4 | **Recurring task auto-assignment** | "Mowing → Jake every Saturday, $25" |
| 5 | **Photo before/after pairs** | Verification quality for bigger jobs |
| 6 | **Job marketplace / claim board** | Post unassigned jobs; workers claim first-come |
| 7 | **Worker streaks & badges** | Light gamification for the kids |
| 8 | **Weekly/monthly earnings statements** | Auto-emailed PDF per worker (parents like this) |
| 9 | **Multi-property support** | Tag tasks by property/location |
| 10 | **Voice quick-add** | Dictate tasks on the go |
| 11 | **Counter-propose on work blocks** | Worker suggests a different day/time instead of just declining |
| 12 | **Spending dashboards** | $ by category/person/month |
| 13 | **Parent/guardian read-only view** | Transparency for minors' earnings |
| 14 | **1099 helper export** | Flag workers crossing $600/yr |
| 15 | **Apple Pay / Tap to Cash logging** | More cash-equivalent methods |

---

## 9. Build Plan & Token Estimate

Phases are independently shippable; estimates are end-to-end agent-session tokens (code generation + file reads + iteration + testing), not just output.

| Phase | Scope | Est. tokens |
|---|---|---|
| 1. Foundation | Next.js scaffold, Docker/Caddy/Postgres, Drizzle schema + migrations, Auth.js (Google + magic link), invites, roles | 300–450k |
| 2. Core tasks | Master list CRUD, quick-add parser, tags/categories/priority, views/filters, recurrence | 350–500k |
| 3. Assignment + worker PWA | Teams, assignment flow, worker UI, offline/service worker, push, install flow | 450–650k |
| 4. Money | Day sheets, verification, payment deep links + confirm-back, ledger, CSV export, notifications/digests | 350–500k |
| 5. Integrations | Google Tasks one-way sync, work blocks + Google Calendar events (.ics fallback), roadmap + voting (seeded), settings | 400–550k |
| 6. Hardening & deploy | E2E tests (Playwright), iOS PWA testing passes, backups, deploy scripts, docs | 250–400k |
| **Total** | | **≈ 2.1M–3.1M tokens** |

Rough translation: ~12–18k lines of TypeScript across ~80–100 files, achievable in 6 focused build sessions (one per phase). Biggest uncertainty: iOS PWA push/deep-link quirks (phase 3) and Google OAuth verification screens (phase 5).

### Out of scope for v1 (explicitly)
Stored payment credentials of any kind · programmatic iMessage · two-way Google sync · native app store builds · multi-owner households (single owner assumed).

---

## 10. Deployment Sketch

**Local-first:** the prototype runs entirely on Doug's machine via `docker compose up` (web + postgres, hot reload). The same compose file (prod variant) deploys to DigitalOcean unchanged — deploy happens only on explicit approval. PWA/push testing locally via `localhost` (treated as secure context) or an ngrok/Tailscale HTTPS tunnel for on-phone testing.

```
DO droplet (1 GB, $6/mo)
└── docker compose
    ├── caddy        :80/:443 → auto-TLS for stax.<domain>
    ├── web          next start (Node 22)
    ├── postgres     volume-backed
    └── backup       nightly pg_dump → DO Spaces
```

Env: `DATABASE_URL`, `AUTH_SECRET`, `GOOGLE_CLIENT_ID/SECRET`, `RESEND_API_KEY`, `VAPID_PUBLIC/PRIVATE`, `ENCRYPTION_KEY`. CI: GitHub Action → build image → SSH deploy on push to `main`.
