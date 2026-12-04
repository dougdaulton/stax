import { requireUser } from "@/lib/authz";
import { getCalendarMonth } from "@/lib/calendar";

import { CalendarView } from "./calendar-view";

export const metadata = { title: "Calendar — Stax" };

type SearchParams = Record<string, string | string[] | undefined>;

function first(v: string | string[] | undefined): string | undefined {
  return Array.isArray(v) ? v[0] : v;
}

export default async function CalendarPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  await requireUser();
  const sp = await searchParams;

  // ?m=YYYY-MM picks the month (default: this month in the household's time
  // zone). The backend returns the whole visible grid, including leading and
  // trailing days, so the desktop month view shows events on adjacent cells.
  const { month, events } = await getCalendarMonth(first(sp.m));

  return <CalendarView monthISO={month} events={events} />;
}
