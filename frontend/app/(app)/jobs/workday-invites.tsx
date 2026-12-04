/**
 * "Work days" section for /jobs (server component): upcoming work days
 * the user is invited to, with date/time, owner message, job count +
 * total value, who else is in, weather, and accept/decline/counter
 * actions. Renders nothing when there are no invites.
 */
import { format, parseISO } from "date-fns";

import { formatCents } from "@/lib/task-types";
import { getMyWorkDayInvites } from "@/lib/workdays";

import { WeatherChip } from "../workdays/workday-card";
import { InviteActionsBar } from "./invite-actions-bar";

function fmtTime(t: string | null): string {
  return t ? t.slice(0, 5) : "";
}

export async function WorkdayInvites({ userId }: { userId: string }) {
  const days = await getMyWorkDayInvites(userId);
  if (days.length === 0) return null;

  return (
    <section className="mt-5">
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
        Work days
      </h2>
      <ul className="space-y-3">
        {days.map((day) => {
          const mine = day.invites[0] ?? null;
          const totalCents = day.tasks.reduce(
            (acc, t) => acc + (t.valueCents ?? 0),
            0
          );
          const timeWindow =
            day.startTime && day.endTime
              ? `${fmtTime(day.startTime)}–${fmtTime(day.endTime)}`
              : day.startTime
                ? `from ${fmtTime(day.startTime)}`
                : null;

          return (
            <li
              key={day.id}
              className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
            >
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-bold text-gray-900">
                  {format(parseISO(day.date), "EEEE, MMM d")}
                </h3>
                {timeWindow ? (
                  <span className="text-sm text-gray-500">{timeWindow}</span>
                ) : null}
                <WeatherChip weather={day.weather} />
              </div>

              {day.message ? (
                <p className="mt-1.5 text-sm text-gray-600">{day.message}</p>
              ) : null}

              <p className="mt-2 text-sm text-gray-500">
                {day.tasks.length} job{day.tasks.length === 1 ? "" : "s"}
                {totalCents > 0 ? (
                  <>
                    {" "}
                    ·{" "}
                    <span className="font-bold text-green-700">
                      {formatCents(totalCents)}
                    </span>
                  </>
                ) : null}
                {day.acceptedCount > 0 ? (
                  <>
                    {" "}
                    ·{" "}
                    <span className="font-medium text-gray-700">
                      {day.acceptedCount}{" "}
                      {day.acceptedCount === 1 ? "other is" : "others are"} in
                    </span>
                  </>
                ) : null}
              </p>

              {mine ? (
                <InviteActionsBar
                  workBlockId={day.id}
                  myStatus={mine.status}
                  myCounterDate={mine.counterDate}
                />
              ) : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
