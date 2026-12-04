/**
 * Shared task-domain types — the contract between the backend's task JSON
 * (TaskOut in backend/app/api/task_schema.py, camelCase) and all UI
 * components. The backend computes score, urgency and quadrant; screens read
 * those fields instead of recomputing them.
 */
import type { MatrixQuadrant } from "./matrix";
import type { RecurrenceRule } from "./recurrence";
import type { UrgencyResult } from "./urgency";

export type TaskStatus =
  | "backlog"
  | "assigned"
  | "in_progress"
  | "done"
  | "verified"
  | "paid";

export type Priority = "p1" | "p2" | "p3";

/** Which 2x2 prioritization model a task uses (see lib/matrix.ts). */
export type PrioritizationModel = "eisenhower" | "triage";

export type TagDTO = { id: string; name: string; color: string };

export type TaskKind = "chore" | "opportunity" | "work" | "project" | "pool";

/** Manual per-task color label (palette keys; see lib/task-colors.ts). */
export type TaskColor =
  | "red"
  | "orange"
  | "amber"
  | "green"
  | "teal"
  | "blue"
  | "purple"
  | "pink"
  | "gray";

export type TaskDTO = {
  id: string;
  listId: string;
  title: string;
  notes: string | null;
  kind: TaskKind;
  category: string | null;
  color: TaskColor | null;
  priority: Priority;
  status: TaskStatus;
  valueCents: number | null;
  dueDate: string | null; // YYYY-MM-DD
  recurrenceRule: RecurrenceRule | null;
  /** Explicit weekday scheduling (0=Sun..6=Sat), additive alongside recurrenceRule. */
  daysOfWeek: number[] | null;
  /** Manually-flagged "needs attention now", independent of due date/lateness. */
  urgent: boolean;
  /** Eisenhower (default, time-bound) vs Triage (delay-cost, undated backlog). */
  prioritizationModel: PrioritizationModel;
  /** Written justification for Triage-mode urgency; null unless required (see
   * lib/matrix.ts::requiresDelayConsequence). */
  delayConsequence: string | null;
  /** YYYY-MM-DD of the last "quiet for today" dismissal, or null. Non-sticky —
   * only suppresses loud late-styling for that same calendar day. */
  quietedOn: string | null;
  /** The project or work day this task belongs to, if any. */
  projectId: string | null;
  sourceTaskId: string | null;
  /** Stable id for a recurring series (see db/schema.ts). Null for one-offs. */
  seriesId: string | null;
  assignedToUserId: string | null;
  assignedTeamId: string | null;
  assigneeName: string | null; // resolved for display (user or team name)
  photoRequired: boolean;
  completedAt: string | null; // ISO
  createdAt: string; // ISO
  tags: TagDTO[];
  /** Transparent priority score: priority weight + age + due proximity
   * (computed by the backend at read time). */
  score: number;
  /** Lateness tier against the household's today (computed by the backend). */
  urgency: UrgencyResult;
  /** Matrix quadrant for this task's prioritization model (computed by the backend). */
  quadrant: MatrixQuadrant;
};

export type TaskFilters = {
  status?: TaskStatus | "open" | "all"; // "open" = backlog|assigned|in_progress
  priority?: Priority;
  category?: string;
  tag?: string;
  search?: string;
  needsAssignment?: boolean; // backlog tasks with no assignee
  sort?: "score" | "due" | "created" | "value";
};

export type TaskFormData = {
  title: string;
  notes?: string | null;
  kind?: TaskKind;
  category?: string | null;
  color?: TaskColor | null;
  priority?: Priority;
  valueCents?: number | null;
  dueDate?: string | null;
  recurrenceRule?: RecurrenceRule | null;
  daysOfWeek?: number[] | null;
  urgent?: boolean;
  prioritizationModel?: PrioritizationModel;
  delayConsequence?: string | null;
  photoRequired?: boolean;
  tags?: string[]; // tag names; created on the fly
};

export type ActionResult<T = undefined> =
  | { ok: true; data?: T }
  | { ok: false; error: string };

/** Priority score, the same formula as the backend's task_score (domain/rules.py).
 * Screens should read TaskDTO.score; this stays for code that only has the raw
 * fields and needs a live estimate. */
export function taskScore(t: {
  priority: Priority;
  dueDate: string | null;
  createdAt: string | Date;
}): number {
  const priorityWeight = t.priority === "p1" ? 100 : t.priority === "p2" ? 50 : 20;

  const created = typeof t.createdAt === "string" ? new Date(t.createdAt) : t.createdAt;
  const ageDays = Math.max(0, (Date.now() - created.getTime()) / 86_400_000);
  const ageBoost = Math.min(25, ageDays); // +1/day, capped at 25

  let dueBoost = 0;
  if (t.dueDate) {
    const daysUntil = (new Date(t.dueDate + "T12:00:00").getTime() - Date.now()) / 86_400_000;
    if (daysUntil < 0) dueBoost = 40; // overdue
    else if (daysUntil <= 1) dueBoost = 30;
    else if (daysUntil <= 3) dueBoost = 20;
    else if (daysUntil <= 7) dueBoost = 10;
  }

  return Math.round(priorityWeight + ageBoost + dueBoost);
}

export function formatCents(cents: number | null): string {
  if (cents == null) return "";
  return (cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: cents % 100 === 0 ? 0 : 2,
  });
}
