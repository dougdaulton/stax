/**
 * Shared lateness/urgency computation for task & chore cards. Replaces the
 * two previously-duplicated inline overdue checks in
 * app/(app)/tasks/task-card.tsx and app/(app)/chores/chore-card.tsx.
 *
 * "Quieted" is a deliberately non-sticky, same-day-only dismissal: quietedOn
 * only suppresses loud late-styling when it equals *today's* date. The
 * instant it's a new day, isQuietedToday flips back to false automatically —
 * no scheduler needed, just a string compare at render time.
 */
import { format } from "date-fns";

import type { TaskStatus } from "./task-types";

export type UrgencyTier = "on-track" | "due-today" | "late-1" | "late-3";

export type UrgencyResult = {
  tier: UrgencyTier;
  /** True when quietedOn === today. Caller decides how to render a quieted
   * late tier vs a loud one — this is intentionally not folded into `tier`. */
  isQuietedToday: boolean;
  /** Whole days past due (0 unless tier is late-1/late-3). */
  daysLate: number;
};

/** Statuses past which a task is "closed" and no longer counts as late. */
export const CLOSED_STATUSES: TaskStatus[] = ["done", "verified", "paid"];

/** This machine's local date. Task views carry the backend's `urgency` (household
 * time zone); prefer that over recomputing with this. */
export function todayStr(): string {
  return format(new Date(), "yyyy-MM-dd");
}

export function computeUrgency({
  dueDate,
  status,
  quietedOn,
  closedStatuses,
}: {
  dueDate: string | null;
  status: TaskStatus;
  quietedOn: string | null;
  closedStatuses: TaskStatus[];
}): UrgencyResult {
  const today = todayStr();
  const isQuietedToday = quietedOn === today;

  if (!dueDate || closedStatuses.includes(status)) {
    return { tier: "on-track", isQuietedToday, daysLate: 0 };
  }
  if (dueDate > today) {
    return { tier: "on-track", isQuietedToday, daysLate: 0 };
  }
  if (dueDate === today) {
    return { tier: "due-today", isQuietedToday, daysLate: 0 };
  }

  const due = new Date(`${dueDate}T00:00:00`);
  const now = new Date(`${today}T00:00:00`);
  const daysLate = Math.round((now.getTime() - due.getTime()) / 86_400_000);

  if (daysLate <= 2) {
    return { tier: "late-1", isQuietedToday, daysLate };
  }
  return { tier: "late-3", isQuietedToday, daysLate };
}

/** "1 day late" / "2 days late" / etc. */
export function lateLabel(daysLate: number): string {
  return `${daysLate} day${daysLate === 1 ? "" : "s"} late`;
}

/** "Seen Jul 10" — shown whenever quietedOn is set, regardless of tier. */
export function seenLabel(quietedOn: string): string {
  return `Seen ${format(new Date(`${quietedOn}T00:00:00`), "MMM d")}`;
}
