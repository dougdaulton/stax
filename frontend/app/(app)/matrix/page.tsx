import Link from "next/link";

import { PriorityDot, formatDueDate } from "@/app/(app)/tasks/task-card";
import { requireUser } from "@/lib/authz";
import type { MatrixQuadrant } from "@/lib/matrix";
import { getMatrix } from "@/lib/task-queries";
import type { PrioritizationModel, TaskDTO } from "@/lib/task-types";

export const metadata = { title: "Matrix — Stax" };

type SearchParams = Record<string, string | string[] | undefined>;

function first(v: string | string[] | undefined): string | undefined {
  return Array.isArray(v) ? v[0] : v;
}

function parseTab(v: string | undefined): PrioritizationModel {
  return v === "triage" ? "triage" : "eisenhower";
}

const QUADRANTS: { key: MatrixQuadrant; label: string }[] = [
  { key: "do-now", label: "Do now" },
  { key: "schedule", label: "Schedule" },
  { key: "delegate", label: "Delegate" },
  { key: "drop", label: "Drop / defer" },
];

function MatrixTaskCard({
  task,
  showDelayConsequence,
}: {
  task: TaskDTO;
  showDelayConsequence: boolean;
}) {
  return (
    <li className="rounded-xl border border-gray-200 bg-white p-3 shadow-sm">
      <div className="flex items-start gap-2">
        <PriorityDot priority={task.priority} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-gray-900">
            {task.title}
          </p>
          <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-gray-500">
            {task.dueDate ? <span>Due {formatDueDate(task.dueDate)}</span> : null}
            {task.assigneeName ? <span>{task.assigneeName}</span> : null}
          </div>
          {showDelayConsequence && task.delayConsequence ? (
            <p className="mt-1 text-xs italic text-gray-500">
              {task.delayConsequence}
            </p>
          ) : null}
        </div>
      </div>
    </li>
  );
}

export default async function MatrixPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  // NOTE: unlike /patterns, which is deliberately admin/parent-only (see
  // app/(app)/patterns/page.tsx — it shows every household member's lateness
  // history side by side, and Doug didn't want kids comparing/competing on
  // that), this Matrix page is each user's own view of their own actionable
  // tasks. Every family member benefits from prioritizing their own work, so
  // this only gates on requireUser() — do NOT change this to requireAdmin().
  await requireUser();
  const sp = await searchParams;
  const tab = parseTab(first(sp.tab));

  // The backend picks the caller's own open tasks of this model and places
  // each in its quadrant (domain/rules.py: compute_quadrant).
  const matrix = await getMatrix(tab);
  const grouped = new Map<MatrixQuadrant, TaskDTO[]>();
  for (const q of QUADRANTS) grouped.set(q.key, []);
  for (const q of matrix.quadrants) grouped.set(q.quadrant, q.tasks);

  return (
    <main className="w-full">
      <h1 className="text-xl font-bold tracking-tight text-gray-900">Matrix</h1>
      <p className="mt-1 text-sm text-gray-500">
        Prioritize your own open tasks — Eisenhower for time-bound work,
        Triage for undated backlog items.
      </p>

      <div className="mt-4 inline-flex rounded-lg border border-gray-300 p-0.5">
        <Link
          href="/matrix?tab=eisenhower"
          className={
            tab === "eisenhower"
              ? "rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white"
              : "rounded-md px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100"
          }
        >
          Eisenhower
        </Link>
        <Link
          href="/matrix?tab=triage"
          className={
            tab === "triage"
              ? "rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white"
              : "rounded-md px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100"
          }
        >
          Triage
        </Link>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
        {QUADRANTS.map((q) => {
          const tasks = grouped.get(q.key) ?? [];
          return (
            <section
              key={q.key}
              className="rounded-2xl border border-gray-200 bg-gray-50 p-4"
            >
              <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-gray-500">
                {q.label}
              </h2>
              {tasks.length === 0 ? (
                <p className="text-xs text-gray-400">Nothing here.</p>
              ) : (
                <ul className="space-y-2">
                  {tasks.map((task) => (
                    <MatrixTaskCard
                      key={task.id}
                      task={task}
                      showDelayConsequence={tab === "triage"}
                    />
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </main>
  );
}
