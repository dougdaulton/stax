# Feature Spec: Manual per-task color labels

**Feature:** 001-task-color · **Status:** implemented · **Date:** 2026-07-05

> First feature authored under the ratified Stax charter (v1.0.0). Per the charter's
> spec-first delivery gate (canon 35–38), new work carries a spec; this is a small,
> additive UI feature so the spec is intentionally lightweight.

## Problem / Why

Tasks already encode priority (dots), status (colored badges), and tags (each with a
color), but there is no way to give an individual task a **manual color label** — the
"color-code my tasks" affordance people expect from Trello / Google Calendar. Owner
request (2026-07-05): add color coding of tasks.

## Scope (this feature)

- A task carries an optional **color** from a small fixed, print-safe palette
  (red, orange, amber, green, teal, blue, purple, pink, gray). Null = no color.
- The color is **independent** of priority/category/status and is set manually.
- Color is an **admin/owner** action (like other task edits). It mirrors onto the live
  linked worker copy so a worker's job card matches the master.

## Out of scope (deferred)

- Auto-coloring by category/priority/assignee (considered; manual chosen — see charter
  Principle re: not fighting existing encodings).
- Color on the in-app calendar events and filtering "by color" (future).
- Bulk color apply (the Gmail-style multi-select bar could gain it later).

## User stories / Acceptance

1. **Set/clear color** — As an admin on `/tasks`, I click the swatch button on a task and
   pick a palette color (or "Clear color"); the task updates immediately. ✅
2. **See color everywhere** — The color shows as a left-edge stripe on the main task card
   and a small swatch on every task row (tasks list, project board, member board) and on
   the printable checklist. ✅
3. **Worker parity** — A colored master task shows the same color on the assignee's job
   card (the color copies to the linked copy at assign time and on later color changes). ✅
4. **No color = unchanged** — Tasks without a color render exactly as before. ✅

## Design / Implementation notes

- **Data:** `tasks.color TEXT NULL` (palette key), migration `0010_rare_ultragirl.sql`
  (additive). `lib/task-colors.ts` holds the palette (key → swatch/stripe classes,
  print-safe) and `asTaskColor()` narrowing. `TaskColor` type + `TaskDTO.color` +
  `TaskFormData.color`; carried centrally through `toTaskDTO`.
- **Actions:** `setTaskColor(id, color|null)` (admin, mirrors to linked copy);
  `color` also handled in `createTask` / `updateTask`; copied in `assignTask` /
  `splitTeamTask`.
- **UI:** `task-color-picker.tsx` (swatch + palette popover) on the admin task card;
  left stripe on `TaskCard`; swatch in `TaskCardBody` (universal) and checklist rows.

## Constitution check

- Principle I (mobile-first): picker is a ≥24px tap target; display is non-interactive.
- Principle VI (ship vertically, gate): `tsc --noEmit` + `next build` green; migration
  additive/idempotent (nullable add). DEV-2: verified via tortu-mcp build path.
- Least-privilege (canon 32): setting color is owner-only; members see it read-only.
