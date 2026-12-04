/**
 * Calendar data (server-only), from the backend. Role-aware there:
 *  - admin: work days they own + dated tasks on their master list
 *  - member: work days they're invited to + dated tasks assigned to them
 */
import { serverApi } from "@/lib/api/server";

export type CalEventType = "workday" | "task";

export type CalEvent = {
  date: string; // YYYY-MM-DD
  type: CalEventType;
  id: string;
  title: string;
  href: string;
  valueCents: number | null;
};

export type CalendarMonth = {
  month: string; // YYYY-MM
  start: string; // first day of the visible grid (a Sunday)
  end: string; // last day of the visible grid (a Saturday)
  events: CalEvent[];
};

/** Events for one date range (inclusive), scoped to the viewer by the backend. */
export async function getCalendarEvents(
  _user: { id: string; role: string },
  fromISO: string,
  toISO: string
): Promise<CalEvent[]> {
  const qs = new URLSearchParams({ from: fromISO, to: toISO });
  return serverApi<CalEvent[]>(`/api/v1/calendar/events?${qs}`);
}

/**
 * One month's grid (whole Sunday-first weeks) and its events. `month` is
 * YYYY-MM; anything else means this month in the household's time zone.
 */
export async function getCalendarMonth(month?: string): Promise<CalendarMonth> {
  const qs = month ? `?m=${encodeURIComponent(month)}` : "";
  return serverApi<CalendarMonth>(`/api/v1/calendar${qs}`);
}
