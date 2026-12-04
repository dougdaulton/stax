/**
 * Patterns — an admin-only, on-demand consistency report for recurring
 * tasks and chores. Not a dashboard widget; a page parents can navigate to
 * at any time. Deliberately gated to admins (parents): it shows every
 * household member's history side by side, and Doug was explicit that kids
 * should not be able to see each other's lateness patterns and compete —
 * this is the one place the "household visibility" research (which
 * generally favors shared visibility for settling disputes) gets
 * overridden by that concern. Each recurring series still stands alone
 * within the page — no ranked leaderboard, no head-to-head comparison —
 * but the page itself is parents-only.
 *
 * Copy tone: neutral, descriptive, third-person-about-the-task. The color
 * pattern in the strip communicates the story; the text stays calm even
 * when a strip is mostly red.
 */
import { requireAdmin } from "@/lib/authz";
import { getPatternsData, type PatternSeries } from "@/lib/patterns";

export const metadata = { title: "Patterns — Stax" };

const STRIP_LENGTH = 10;

function OccurrenceStrip({ series }: { series: PatternSeries }) {
  const padding = Math.max(0, STRIP_LENGTH - series.occurrences.length);

  return (
    <div className="flex items-center gap-1">
      {Array.from({ length: padding }).map((_, i) => (
        <span
          key={`pad-${i}`}
          className="size-4 rounded-sm bg-gray-100"
          title="No occurrence yet"
        />
      ))}
      {series.occurrences.map((o) => (
        <span
          key={o.id}
          className={`size-4 rounded-sm ${o.wasLate ? "bg-red-300" : "bg-green-400"}`}
          title={`${o.dueDate} — ${o.wasLate ? "completed late" : "on time"}`}
        />
      ))}
    </div>
  );
}

function SeriesRow({ series }: { series: PatternSeries }) {
  return (
    <li className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
      <p className="truncate text-sm font-semibold text-gray-900">{series.title}</p>
      <div className="mt-2">
        <OccurrenceStrip series={series} />
      </div>
      <p className="mt-2 text-xs text-gray-500">
        On time {series.onTimeCount} of the last {series.total}.
      </p>
    </li>
  );
}

export default async function PatternsPage() {
  await requireAdmin();
  const series = await getPatternsData();

  // Group by assignee as a plain section heading — not a ranking. Series
  // with no assignee land in a shared "Unassigned" section.
  const groups = new Map<string, PatternSeries[]>();
  for (const s of series) {
    const key = s.assigneeName ?? "Unassigned";
    const list = groups.get(key) ?? [];
    list.push(s);
    groups.set(key, list);
  }
  const groupNames = [...groups.keys()].sort((a, b) => {
    if (a === "Unassigned") return 1;
    if (b === "Unassigned") return -1;
    return a.localeCompare(b);
  });

  return (
    <main className="w-full">
      <h1 className="text-xl font-bold tracking-tight text-gray-900">Patterns</h1>
      <p className="mt-1 text-sm text-gray-500">
        How recurring tasks and chores have been trending lately — recency, not
        a running tally.
      </p>

      <div className="mt-6 space-y-8">
        {groupNames.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-gray-200 bg-white px-4 py-8 text-center text-sm text-gray-500">
            No recurring series with enough history yet.
          </p>
        ) : (
          groupNames.map((name) => (
            <section key={name}>
              <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
                {name}
              </h2>
              <ul className="space-y-3">
                {(groups.get(name) ?? []).map((s) => (
                  <SeriesRow key={s.seriesId} series={s} />
                ))}
              </ul>
            </section>
          ))
        )}
      </div>
    </main>
  );
}
