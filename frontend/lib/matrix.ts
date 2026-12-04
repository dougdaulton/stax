/**
 * Task-prioritization "matrix" logic — a pure mapping from a task's
 * priority/urgency signals to one of the classic 2x2 quadrants. Two models
 * share the same four quadrant verbs (see app/(app)/matrix/page.tsx):
 *
 *  - "eisenhower" (default): Important x Urgent, for time-bound work.
 *    Urgency comes from the manual `urgent` flag OR the due-date-driven
 *    urgency tier from lib/urgency.ts (due today / late).
 *  - "triage": Important x Delay-Cost, for undated backlog-style work where
 *    a due date isn't the point. "High delay-cost" is read purely from the
 *    manual `urgent` flag — due dates don't factor in.
 *
 * Doug's source material (see _inbox/from-fable-eisenhower-prioritization-*)
 * didn't specify separate quadrant labels for Triage, so both models reuse
 * "do-now" / "schedule" / "delegate" / "drop".
 */
import type { Priority, PrioritizationModel } from "./task-types";
import type { UrgencyTier } from "./urgency";

export type MatrixQuadrant = "do-now" | "schedule" | "delegate" | "drop";

const URGENT_TIERS: UrgencyTier[] = ["due-today", "late-1", "late-3"];

export function computeQuadrant(params: {
  prioritizationModel: PrioritizationModel;
  priority: Priority;
  urgent: boolean;
  urgencyTier: UrgencyTier;
}): MatrixQuadrant {
  const { prioritizationModel, priority, urgent, urgencyTier } = params;

  // Note: task-edit-form.tsx's priority <select> literally labels p1
  // "urgent" in its UI copy — a pre-existing naming collision with this
  // separate `urgent` boolean. Don't confuse the two; "Important" below is
  // driven purely by `priority`, never by that label text.
  const important = priority === "p1" || priority === "p2";

  const isUrgent =
    prioritizationModel === "triage"
      ? urgent
      : urgent || URGENT_TIERS.includes(urgencyTier);

  if (important && isUrgent) return "do-now";
  if (important && !isUrgent) return "schedule";
  if (!important && isUrgent) return "delegate";
  return "drop";
}

/**
 * Gating rule for the written delay-consequence justification: required
 * specifically when a Triage-mode task is ALSO marked urgent/high-delay-cost
 * — mirrors Eisenhower, where non-urgent items need no explanation either.
 */
export function requiresDelayConsequence(
  prioritizationModel: PrioritizationModel,
  urgent: boolean
): boolean {
  return prioritizationModel === "triage" && urgent === true;
}
