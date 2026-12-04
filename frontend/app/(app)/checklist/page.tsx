import { format, parseISO } from "date-fns";
import Link from "next/link";
import { redirect } from "next/navigation";

import { requireUser } from "@/lib/authz";
import { getChecklistFor, type ChecklistGroup } from "@/lib/projects";
import { TASK_COLOR_META } from "@/lib/task-colors";
import { formatCents } from "@/lib/task-types";

import { PrintButton } from "./print-button";

export const metadata = { title: "Checklist — Stax" };

type SearchParams = Record<string, string | string[] | undefined>;

function first(v: string | string[] | undefined): string | undefined {
  return Array.isArray(v) ? v[0] : v;
}

function GroupBlock({ group }: { group: ChecklistGroup }) {
  const icon =
    group.kind === "workday" ? "📅" : group.kind === "project" ? "📁" : "•";
  return (
    <section className="mb-5 break-inside-avoid">
      <h2 className="mb-1.5 border-b border-gray-300 pb-1 text-base font-bold text-gray-900">
        {icon} {group.name}
        {group.date ? (
          <span className="ml-2 text-sm font-normal text-gray-500">
            {format(parseISO(group.date), "EEE, MMM d")}
          </span>
        ) : null}
      </h2>
      <ul className="space-y-1.5">
        {group.tasks.map((t) => (
          <li key={t.id} className="flex items-baseline gap-2 text-sm">
            <span
              className="mt-0.5 inline-block size-4 shrink-0 rounded-sm border border-gray-500"
              aria-hidden
            />
            {t.color ? (
              <span
                className={`mt-1 inline-block size-2.5 shrink-0 rounded-full ${TASK_COLOR_META[t.color].swatch}`}
                aria-hidden
              />
            ) : null}
            <span className="flex-1 text-gray-900">{t.title}</span>
            {t.dueDate ? (
              <span className="shrink-0 text-xs text-gray-500">
                {format(parseISO(t.dueDate), "MMM d")}
              </span>
            ) : null}
            {t.valueCents != null ? (
              <span className="shrink-0 text-xs font-semibold text-gray-700">
                {formatCents(t.valueCents)}
              </span>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

export default async function ChecklistPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const user = await requireUser();
  const sp = await searchParams;

  const requested = first(sp.u);
  let targetId = user.id;
  if (requested && requested !== user.id) {
    // Only an admin may print someone else's checklist.
    if (user.role !== "admin") redirect("/checklist");
    targetId = requested;
  }

  const checklist = await getChecklistFor(targetId);
  const totalTasks = checklist.groups.reduce(
    (acc, g) => acc + g.tasks.length,
    0
  );
  const printingForOther = targetId !== user.id;

  return (
    <main className="mx-auto w-full max-w-2xl">
      <div className="mb-4 flex items-center justify-between gap-3 print:hidden">
        <Link
          href="/projects"
          className="text-sm text-brand-600 hover:text-brand-700"
        >
          ← Back
        </Link>
        {totalTasks > 0 ? <PrintButton /> : null}
      </div>

      <header className="mb-5">
        <h1 className="text-xl font-bold tracking-tight text-gray-900">
          Checklist{checklist.personName ? ` — ${checklist.personName}` : ""}
        </h1>
        <p className="mt-0.5 text-sm text-gray-500">
          {totalTasks} open {totalTasks === 1 ? "task" : "tasks"} ·{" "}
          {format(parseISO(checklist.generatedAt), "EEE, MMM d, yyyy")}
          {printingForOther ? " · printed by admin" : ""}
        </p>
      </header>

      {totalTasks === 0 ? (
        <p className="rounded-2xl border border-dashed border-gray-200 bg-white px-4 py-10 text-center text-sm text-gray-500">
          No open tasks to print.
        </p>
      ) : (
        <div>
          {checklist.groups.map((g) => (
            <GroupBlock key={`${g.kind}:${g.id ?? "loose"}`} group={g} />
          ))}
        </div>
      )}
    </main>
  );
}
