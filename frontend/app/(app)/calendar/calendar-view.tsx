"use client";

import {
  addMonths,
  eachDayOfInterval,
  endOfMonth,
  endOfWeek,
  format,
  isSameMonth,
  isToday,
  parseISO,
  startOfMonth,
  startOfWeek,
  subMonths,
} from "date-fns";
import Link from "next/link";

import type { CalEvent } from "@/lib/calendar";

import { useViewMode } from "@/components/view-mode";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function EventPill({ ev }: { ev: CalEvent }) {
  const cls =
    ev.type === "workday"
      ? "bg-brand-100 text-brand-800"
      : "bg-gray-100 text-gray-700";
  return (
    <Link
      href={ev.href}
      className={`block truncate rounded px-1 py-0.5 text-[11px] font-medium leading-tight ${cls}`}
      title={ev.title}
    >
      {ev.type === "workday" ? "🛠 " : ""}
      {ev.title}
    </Link>
  );
}

/** Full-width agenda row (phone). Bigger tap target than a grid pill. */
function AgendaRow({ ev }: { ev: CalEvent }) {
  return (
    <Link
      href={ev.href}
      className="flex items-center gap-2 rounded-xl border border-gray-200 bg-white px-3 py-2.5"
    >
      <span
        className={`inline-block size-2.5 shrink-0 rounded-full ${
          ev.type === "workday" ? "bg-brand-500" : "bg-gray-400"
        }`}
        aria-hidden
      />
      <span className="min-w-0 flex-1 truncate text-sm text-gray-800">
        {ev.type === "workday" ? "🛠 " : ""}
        {ev.title}
      </span>
      <span className="shrink-0 text-xs text-gray-500">
        {ev.type === "workday" ? "Work day" : "Task"}
      </span>
    </Link>
  );
}

export function CalendarView({
  monthISO,
  events,
}: {
  monthISO: string;
  events: CalEvent[];
}) {
  const { effective } = useViewMode();
  const month = startOfMonth(parseISO(`${monthISO}-01`));

  const byDate = new Map<string, CalEvent[]>();
  for (const ev of events) {
    const list = byDate.get(ev.date) ?? [];
    list.push(ev);
    byDate.set(ev.date, list);
  }

  const prev = format(subMonths(month, 1), "yyyy-MM");
  const next = format(addMonths(month, 1), "yyyy-MM");

  const header = (
    <header className="mb-4 flex items-center justify-between gap-3">
      <h1 className="text-xl font-bold tracking-tight text-gray-900">
        {format(month, "MMMM yyyy")}
      </h1>
      <div className="flex items-center gap-1">
        <Link
          href={`/calendar?m=${prev}`}
          aria-label="Previous month"
          className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50"
        >
          ‹
        </Link>
        <Link
          href="/calendar"
          className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50"
        >
          Today
        </Link>
        <Link
          href={`/calendar?m=${next}`}
          aria-label="Next month"
          className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50"
        >
          ›
        </Link>
      </div>
    </header>
  );

  // ---- Phone: agenda list (the grid is unreadable at ~380px) ----
  if (effective === "phone") {
    const monthDays = eachDayOfInterval({
      start: startOfMonth(month),
      end: endOfMonth(month),
    });
    const withEvents = monthDays
      .map((d) => ({ d, key: format(d, "yyyy-MM-dd") }))
      .filter(({ key }) => (byDate.get(key)?.length ?? 0) > 0);

    return (
      <main className="w-full">
        {header}
        {withEvents.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-gray-200 bg-white px-4 py-10 text-center text-sm text-gray-500">
            Nothing scheduled this month.
          </p>
        ) : (
          <div className="space-y-4">
            {withEvents.map(({ d, key }) => (
              <section key={key}>
                <h2
                  className={`mb-1.5 text-sm font-semibold ${
                    isToday(d) ? "text-brand-700" : "text-gray-700"
                  }`}
                >
                  {format(d, "EEE, MMM d")}
                  {isToday(d) ? " · Today" : ""}
                </h2>
                <div className="space-y-1.5">
                  {(byDate.get(key) ?? []).map((ev) => (
                    <AgendaRow key={`${ev.type}:${ev.id}`} ev={ev} />
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
        <Legend />
      </main>
    );
  }

  // ---- Tablet / desktop: month grid ----
  const gridStart = startOfWeek(startOfMonth(month), { weekStartsOn: 0 });
  const gridEnd = endOfWeek(endOfMonth(month), { weekStartsOn: 0 });
  const days = eachDayOfInterval({ start: gridStart, end: gridEnd });

  return (
    <main className="w-full">
      {header}
      <div className="grid grid-cols-7 gap-px overflow-hidden rounded-xl border border-gray-200 bg-gray-200 text-center">
        {WEEKDAYS.map((d) => (
          <div
            key={d}
            className="bg-gray-50 py-1.5 text-xs font-semibold text-gray-500"
          >
            {d}
          </div>
        ))}
        {days.map((day) => {
          const key = format(day, "yyyy-MM-dd");
          const inMonth = isSameMonth(day, month);
          const today = isToday(day);
          const dayEvents = byDate.get(key) ?? [];
          return (
            <div
              key={key}
              className={`min-h-20 bg-white p-1 text-left align-top ${
                inMonth ? "" : "bg-gray-50/60"
              }`}
            >
              <div
                className={`mb-1 text-right text-xs ${
                  today
                    ? "font-bold text-brand-700"
                    : inMonth
                      ? "text-gray-500"
                      : "text-gray-300"
                }`}
              >
                {today ? (
                  <span className="inline-flex size-5 items-center justify-center rounded-full bg-brand-600 text-white">
                    {format(day, "d")}
                  </span>
                ) : (
                  format(day, "d")
                )}
              </div>
              <div className="space-y-0.5">
                {dayEvents.slice(0, 3).map((ev) => (
                  <EventPill key={`${ev.type}:${ev.id}`} ev={ev} />
                ))}
                {dayEvents.length > 3 ? (
                  <details className="group">
                    <summary className="cursor-pointer list-none px-1 text-[11px] text-gray-500 hover:text-gray-700">
                      +{dayEvents.length - 3} more
                    </summary>
                    <div className="mt-0.5 space-y-0.5">
                      {dayEvents.slice(3).map((ev) => (
                        <EventPill key={`more:${ev.type}:${ev.id}`} ev={ev} />
                      ))}
                    </div>
                  </details>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
      <Legend />
    </main>
  );
}

function Legend() {
  return (
    <p className="mt-3 flex items-center gap-4 text-xs text-gray-500">
      <span className="inline-flex items-center gap-1">
        <span className="inline-block size-3 rounded bg-brand-100" /> Work day
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block size-3 rounded bg-gray-100" /> Task due
      </span>
    </p>
  );
}
