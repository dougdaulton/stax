"use client";

/**
 * Owner card for a work day: date headline, time window, weather chip,
 * stacked jobs with total value, invite response rows, and — when people
 * counter-propose or everyone is out — a one-tap reschedule control plus
 * a cancel button.
 */
import { format, parseISO } from "date-fns";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { formatCents } from "@/lib/task-types";
import type { WorkDayDTO, WorkDayInviteDTO } from "@/lib/workdays";

import { cancelWorkDay, rescheduleWorkDay } from "./actions";

function fmtTime(t: string | null): string {
  return t ? t.slice(0, 5) : "";
}

function todayStr(): string {
  return format(new Date(), "yyyy-MM-dd");
}

/**
 * Weather chip: amber when rain is likely (>=50%), gray otherwise. The
 * forecast comes from Open-Meteo, whose data is CC BY 4.0: its terms ask for
 * a link to Open-Meteo.com wherever the data is shown, so the credit sits
 * beside the chip.
 */
export function WeatherChip({
  weather,
}: {
  weather: WorkDayDTO["weather"];
}) {
  const t = useTranslations("stax.weather");
  if (!weather) return null;
  const rainy = weather.precipProbability >= 50;
  return (
    <>
      <span
        title={`High ${weather.maxF}°F / low ${weather.minF}°F · ${weather.precipProbability}% precip`}
        className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium ${
          rainy ? "bg-amber-100 text-amber-800" : "bg-gray-100 text-gray-600"
        }`}
      >
        {rainy ? "🌦" : "☀️"} {weather.maxF}° · {weather.summary}
      </span>
      <span className="text-xs text-gray-500">
        {t.rich("attribution", {
          link: (chunks) => (
            <a
              href="https://open-meteo.com/"
              target="_blank"
              rel="noopener noreferrer"
              className="underline underline-offset-2 hover:text-gray-700 focus-visible:rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gray-500"
            >
              {chunks}
            </a>
          ),
        })}
      </span>
    </>
  );
}

function InviteRow({ invite }: { invite: WorkDayInviteDTO }) {
  const pill =
    invite.status === "accepted" ? (
      <span className="rounded-full bg-green-100 px-2.5 py-0.5 text-xs font-semibold text-green-700">
        In
      </span>
    ) : invite.status === "declined" ? (
      <span className="rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-semibold text-red-700">
        Out
      </span>
    ) : invite.status === "countered" && invite.counterDate ? (
      <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">
        Suggests {format(parseISO(invite.counterDate), "EEE MMM d")}
      </span>
    ) : (
      <span className="rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-semibold text-gray-600">
        Invited
      </span>
    );

  return (
    <li className="flex items-start justify-between gap-2 py-1.5">
      <div className="min-w-0">
        <span className="text-sm font-medium text-gray-800">
          {invite.name ?? "Unknown"}
        </span>
        {invite.status === "countered" && invite.counterNote ? (
          <p className="mt-0.5 text-xs italic text-gray-500">
            &ldquo;{invite.counterNote}&rdquo;
          </p>
        ) : null}
      </div>
      {pill}
    </li>
  );
}

/** Most common counterDate among countered invites (ties: earliest date). */
function popularCounterDate(invites: WorkDayInviteDTO[]): string | null {
  const counts = new Map<string, number>();
  for (const i of invites) {
    if (i.status === "countered" && i.counterDate) {
      counts.set(i.counterDate, (counts.get(i.counterDate) ?? 0) + 1);
    }
  }
  let best: string | null = null;
  let bestCount = 0;
  for (const [d, c] of [...counts.entries()].sort()) {
    if (c > bestCount) {
      best = d;
      bestCount = c;
    }
  }
  return best;
}

export function WorkdayCard({ day }: { day: WorkDayDTO }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const suggested = popularCounterDate(day.invites);
  const [newDate, setNewDate] = useState(suggested ?? day.date);

  const hasCounters = day.invites.some((i) => i.status === "countered");
  const allOut =
    day.invites.length > 0 &&
    day.invites.every(
      (i) => i.status === "declined" || i.status === "countered"
    );
  const cancelled = day.status === "declined";
  const completed = day.status === "completed";
  const showReschedule = !cancelled && !completed && (hasCounters || allOut);

  const totalCents = day.tasks.reduce((acc, t) => acc + (t.valueCents ?? 0), 0);
  const timeWindow =
    day.startTime && day.endTime
      ? `${fmtTime(day.startTime)}–${fmtTime(day.endTime)}`
      : day.startTime
        ? `from ${fmtTime(day.startTime)}`
        : null;

  function onReschedule() {
    setError(null);
    startTransition(async () => {
      const res = await rescheduleWorkDay(
        day.id,
        newDate,
        day.startTime,
        day.endTime
      );
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  function onCancel() {
    if (!window.confirm("Cancel this work day? Everyone will be notified.")) {
      return;
    }
    setError(null);
    startTransition(async () => {
      const res = await cancelWorkDay(day.id);
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  return (
    <div
      className={`rounded-2xl border border-gray-200 bg-white p-4 shadow-sm ${
        cancelled ? "opacity-60" : ""
      } ${pending ? "opacity-50" : ""}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-base font-bold text-gray-900">
          {format(parseISO(day.date), "EEEE, MMM d")}
        </h3>
        {timeWindow ? (
          <span className="text-sm text-gray-500">{timeWindow}</span>
        ) : null}
        <WeatherChip weather={day.weather} />
        {cancelled ? (
          <span className="rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-semibold text-red-700">
            Cancelled
          </span>
        ) : completed ? (
          <span className="rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-semibold text-gray-600">
            Completed
          </span>
        ) : allOut ? (
          <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">
            Everyone&apos;s out
          </span>
        ) : null}
      </div>

      {day.message ? (
        <p className="mt-1.5 text-sm text-gray-600">{day.message}</p>
      ) : null}

      {day.tasks.length > 0 ? (
        <div className="mt-3 rounded-xl bg-gray-50 px-3 py-2">
          <ul className="divide-y divide-gray-100">
            {day.tasks.map((t) => (
              <li
                key={t.id}
                className="flex items-baseline justify-between gap-2 py-1.5"
              >
                <span className="min-w-0 truncate text-sm text-gray-700">
                  {t.title}
                </span>
                {t.valueCents != null ? (
                  <span className="shrink-0 text-xs font-bold text-green-700">
                    {formatCents(t.valueCents)}
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
          {totalCents > 0 ? (
            <p className="mt-1 border-t border-gray-200 pt-1.5 text-right text-sm font-bold text-green-700">
              {formatCents(totalCents)} total
            </p>
          ) : null}
        </div>
      ) : null}

      <ul className="mt-3 divide-y divide-gray-100">
        {day.invites.map((i) => (
          <InviteRow key={i.userId} invite={i} />
        ))}
      </ul>

      {showReschedule ? (
        <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3">
          <p className="text-xs font-semibold text-amber-800">
            Reschedule{suggested ? " — most popular suggestion prefilled" : ""}
          </p>
          <div className="mt-2 flex items-center gap-2">
            <input
              type="date"
              aria-label="New date"
              value={newDate}
              min={todayStr()}
              onChange={(e) => setNewDate(e.target.value)}
              className="flex-1 rounded-xl border border-gray-300 bg-white px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none"
            />
            <button
              type="button"
              disabled={pending || !newDate}
              onClick={onReschedule}
              className="rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
            >
              Apply
            </button>
          </div>
        </div>
      ) : null}

      {!cancelled && !completed ? (
        <div className="mt-3 flex justify-end">
          <button
            type="button"
            disabled={pending}
            onClick={onCancel}
            className="rounded-xl border border-gray-200 px-3.5 py-2 text-xs font-medium text-gray-500 hover:border-red-300 hover:text-red-600 disabled:opacity-60"
          >
            Cancel day
          </button>
        </div>
      ) : null}

      {error ? (
        <p role="alert" className="mt-2 text-xs font-medium text-red-600">
          {error}
        </p>
      ) : null}
    </div>
  );
}
