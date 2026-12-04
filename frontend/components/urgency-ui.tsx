/**
 * Small presentational pieces shared by task-card.tsx and chore-card.tsx for
 * the urgency/lateness treatment (see lib/urgency.ts). No client state here —
 * pure display, safe to use from either a server or client component tree.
 */
import { seenLabel } from "@/lib/urgency";

const WEEKDAY_LETTERS = ["S", "M", "T", "W", "T", "F", "S"];

/**
 * Compact 7-dot weekday strip. Days present in `daysOfWeek` render filled
 * (brand color); other days render muted. Today's dot always gets a ring so
 * it's identifiable regardless of whether it's a scheduled day.
 */
export function DayOfWeekStrip({ daysOfWeek }: { daysOfWeek: number[] }) {
  const today = new Date().getDay();
  const scheduled = new Set(daysOfWeek);

  return (
    <div className="mt-1.5 flex items-center gap-1" title="Scheduled days">
      {WEEKDAY_LETTERS.map((letter, day) => {
        const isScheduled = scheduled.has(day);
        const isToday = day === today;
        return (
          <span
            key={day}
            className={`flex size-5 items-center justify-center rounded-full text-[9px] font-semibold ${
              isScheduled
                ? "bg-brand-600 text-white"
                : "bg-gray-100 text-gray-400"
            } ${isToday ? "ring-2 ring-offset-1 ring-brand-700" : ""}`}
          >
            {letter}
          </span>
        );
      })}
    </div>
  );
}

/** Small red pill — visually and semantically distinct from lateness styling. */
export function UrgentPill() {
  return (
    <span className="inline-block w-fit rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-700">
      Urgent
    </span>
  );
}

/** "Seen Jul 10" — shown whenever quietedOn is set, regardless of tier. */
export function QuietedSubline({ quietedOn }: { quietedOn: string }) {
  return <p className="mt-0.5 text-xs text-gray-500">{seenLabel(quietedOn)}</p>;
}
