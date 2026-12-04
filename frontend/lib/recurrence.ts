/**
 * Minimal recurrence: a small fixed set of presets stored as plain strings
 * in tasks.recurrence_rule. When a recurring task is completed, the data
 * layer spawns the next instance with the due date advanced.
 */
import { addDays, addMonths, format, parseISO } from "date-fns";

export type RecurrenceRule = "daily" | "weekly" | "biweekly" | "monthly";

export const RECURRENCE_RULES: RecurrenceRule[] = [
  "daily",
  "weekly",
  "biweekly",
  "monthly",
];

export function isRecurrenceRule(v: unknown): v is RecurrenceRule {
  return typeof v === "string" && (RECURRENCE_RULES as string[]).includes(v);
}

export function recurrenceLabel(rule: RecurrenceRule): string {
  switch (rule) {
    case "daily":
      return "Every day";
    case "weekly":
      return "Every week";
    case "biweekly":
      return "Every 2 weeks";
    case "monthly":
      return "Every month";
  }
}

/**
 * Next due date after completing an instance.
 * Based on the prior due date when one exists (keeps cadence anchored),
 * otherwise on the completion date.
 */
export function nextDueDate(
  rule: RecurrenceRule,
  fromDate: string | null, // YYYY-MM-DD (prior due date) or null
  completedOn: Date = new Date()
): string {
  const base = fromDate ? parseISO(fromDate) : completedOn;
  // If the prior due date is far in the past, advance from today instead
  // so we don't generate a pile of already-overdue instances.
  const anchor = base < addDays(completedOn, -60) ? completedOn : base;

  switch (rule) {
    case "daily":
      return format(addDays(anchor, 1), "yyyy-MM-dd");
    case "weekly":
      return format(addDays(anchor, 7), "yyyy-MM-dd");
    case "biweekly":
      return format(addDays(anchor, 14), "yyyy-MM-dd");
    case "monthly":
      return format(addMonths(anchor, 1), "yyyy-MM-dd");
  }
}
