/**
 * Quick-add parser.
 *
 *   "Clean gutters @yard !p1 $40 #fall-prep #urgent due:fri every:week"
 *
 * Tokens (any order, anywhere in the string):
 *   @category      → category (single; last wins)
 *   !p1 !p2 !p3    → priority (default p2)
 *   $40 / $40.50   → valueCents
 *   #tag           → tags (multiple)
 *   due:<when>     → dueDate (today, tomorrow, mon..sun, 6/15, 2026-06-15)
 *   every:<freq>   → recurrence (day|daily, week|weekly, 2weeks|biweekly,
 *                    month|monthly)
 * Everything left over (whitespace-normalized) is the title.
 *
 * The backend has the same parser (domain/rules.py: parse_quick_add) and uses it
 * for quick-add and import, with dates relative to the household's today.
 * This copy stays for screens that still parse in the browser.
 */
import { addDays, format, nextDay, type Day } from "date-fns";
import type { RecurrenceRule } from "./recurrence";

export type QuickAddResult = {
  title: string;
  category: string | null;
  priority: "p1" | "p2" | "p3";
  valueCents: number | null;
  tags: string[];
  dueDate: string | null; // YYYY-MM-DD
  recurrence: RecurrenceRule | null;
};

const WEEKDAYS: Record<string, Day> = {
  sun: 0, sunday: 0,
  mon: 1, monday: 1,
  tue: 2, tues: 2, tuesday: 2,
  wed: 3, wednesday: 3,
  thu: 4, thur: 4, thurs: 4, thursday: 4,
  fri: 5, friday: 5,
  sat: 6, saturday: 6,
};

function parseDue(raw: string, now: Date): string | null {
  const v = raw.toLowerCase();
  if (v === "today") return format(now, "yyyy-MM-dd");
  if (v === "tomorrow" || v === "tmrw") return format(addDays(now, 1), "yyyy-MM-dd");
  if (v in WEEKDAYS) return format(nextDay(now, WEEKDAYS[v]), "yyyy-MM-dd");
  // ISO date
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return v;
  // M/D or M/D/YYYY
  const md = v.match(/^(\d{1,2})\/(\d{1,2})(?:\/(\d{2,4}))?$/);
  if (md) {
    const month = Number(md[1]);
    const day = Number(md[2]);
    let year = md[3] ? Number(md[3]) : now.getFullYear();
    if (year < 100) year += 2000;
    if (month >= 1 && month <= 12 && day >= 1 && day <= 31) {
      const d = new Date(year, month - 1, day);
      // if M/D without year already passed, assume next year
      if (!md[3] && d < addDays(now, -1)) d.setFullYear(year + 1);
      return format(d, "yyyy-MM-dd");
    }
  }
  return null;
}

function parseRecurrence(raw: string): RecurrenceRule | null {
  switch (raw.toLowerCase()) {
    case "day":
    case "daily":
      return "daily";
    case "week":
    case "weekly":
      return "weekly";
    case "2weeks":
    case "biweekly":
    case "fortnight":
      return "biweekly";
    case "month":
    case "monthly":
      return "monthly";
    default:
      return null;
  }
}

export function parseQuickAdd(input: string, now: Date = new Date()): QuickAddResult {
  let category: string | null = null;
  let priority: "p1" | "p2" | "p3" = "p2";
  let valueCents: number | null = null;
  let dueDate: string | null = null;
  let recurrence: RecurrenceRule | null = null;
  const tags: string[] = [];
  const titleParts: string[] = [];

  for (const token of input.trim().split(/\s+/)) {
    if (token.length > 1 && token.startsWith("@")) {
      category = token.slice(1).toLowerCase();
      continue;
    }
    if (/^!p[123]$/i.test(token)) {
      priority = token.slice(1).toLowerCase() as "p1" | "p2" | "p3";
      continue;
    }
    const money = token.match(/^\$(\d+(?:\.\d{1,2})?)$/);
    if (money) {
      valueCents = Math.round(parseFloat(money[1]) * 100);
      continue;
    }
    if (token.length > 1 && token.startsWith("#")) {
      const tag = token.slice(1).toLowerCase();
      if (!tags.includes(tag)) tags.push(tag);
      continue;
    }
    const due = token.match(/^due:(.+)$/i);
    if (due) {
      const parsed = parseDue(due[1], now);
      if (parsed) {
        dueDate = parsed;
        continue;
      }
    }
    const every = token.match(/^every:(.+)$/i);
    if (every) {
      const parsed = parseRecurrence(every[1]);
      if (parsed) {
        recurrence = parsed;
        continue;
      }
    }
    titleParts.push(token);
  }

  return {
    title: titleParts.join(" "),
    category,
    priority,
    valueCents,
    tags,
    dueDate,
    recurrence,
  };
}
