/**
 * Worker earnings (Phase 3) — status-based for now: pending = done|verified
 * awaiting review/payment, paid = status "paid". Phase 4 will switch the
 * paid side to the payments table.
 */
import Link from "next/link";

import { StatusBadge } from "@/app/(app)/tasks/task-card";
import { requireUser } from "@/lib/authz";
import { formatCents, type TaskDTO } from "@/lib/task-types";
import { getMyEarnings } from "@/lib/worker-queries";

export const metadata = { title: "Earnings — Stax" };

function EarningRow({ task }: { task: TaskDTO }) {
  return (
    <li className="flex items-center justify-between gap-3 py-2.5">
      <div className="min-w-0 flex-1">
        <Link
          href={`/jobs/${task.id}`}
          className="block truncate text-sm font-medium text-gray-900 hover:text-brand-600"
        >
          {task.title}
        </Link>
        <div className="mt-0.5">
          <StatusBadge status={task.status} />
        </div>
      </div>
      <span className="shrink-0 text-sm font-bold text-green-700">
        {task.valueCents != null ? formatCents(task.valueCents) : "—"}
      </span>
    </li>
  );
}

export default async function EarningsPage() {
  const user = await requireUser();
  const { pending, paid } = await getMyEarnings(user.id);

  return (
    <main className="w-full">
      <Link
        href="/jobs"
        className="mb-4 inline-block text-sm font-medium text-brand-600 hover:text-brand-700"
      >
        &larr; Back to my jobs
      </Link>

      <h1 className="text-xl font-bold tracking-tight text-gray-900">
        Earnings
      </h1>

      <div className="mt-5 space-y-4">
        {/* Pending */}
        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-500">
            Pending
          </h2>
          <p className="mt-1 text-3xl font-bold tracking-tight text-green-700">
            {formatCents(pending.totalCents) || "$0"}
          </p>
          {pending.tasks.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500">
              Nothing pending right now.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-gray-100">
              {pending.tasks.map((t) => (
                <EarningRow key={t.id} task={t} />
              ))}
            </ul>
          )}
          <p className="mt-3 text-xs text-gray-500">
            Payouts come after the owner reviews your work.
          </p>
        </section>

        {/* Paid */}
        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-500">
            Paid
          </h2>
          <p className="mt-1 text-3xl font-bold tracking-tight text-gray-900">
            {formatCents(paid.totalCents) || "$0"}
          </p>
          <p className="mt-0.5 text-sm text-gray-500">
            {formatCents(paid.last30Cents) || "$0"} in the last 30 days
          </p>
          {paid.tasks.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500">No payouts yet.</p>
          ) : (
            <ul className="mt-3 divide-y divide-gray-100">
              {paid.tasks.map((t) => (
                <EarningRow key={t.id} task={t} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </main>
  );
}
