/**
 * Worker home (Phase 3): "Today", "Up next", and "Recently done" job
 * boards. Owners can land here too (they see their own assigned jobs, if
 * any) with a pointer back to the master list.
 */
import Link from "next/link";

import { requireUser } from "@/lib/authz";
import { formatCents } from "@/lib/task-types";
import { getMyJobs } from "@/lib/worker-queries";

import { JobCard } from "./job-card";
import { WorkdayInvites } from "./workday-invites";

export const metadata = { title: "My Jobs — Stax" };

export default async function JobsPage() {
  const user = await requireUser();
  const { today, upcoming, done } = await getMyJobs(user.id);

  const hasAny = today.length + upcoming.length + done.length > 0;
  const doneTotalCents = done.reduce((acc, t) => acc + (t.valueCents ?? 0), 0);

  return (
    <main className="w-full">
      <div className="flex items-baseline justify-between gap-2">
        <h1 className="text-xl font-bold tracking-tight text-gray-900">
          My Jobs
        </h1>
        <div className="flex items-center gap-3">
          <Link
            href="/checklist"
            className="text-sm font-medium text-gray-500 hover:text-gray-700"
          >
            🖨 Checklist
          </Link>
          <Link
            href="/jobs/earnings"
            className="text-sm font-medium text-brand-600 hover:text-brand-700"
          >
            Earnings &rarr;
          </Link>
        </div>
      </div>

      {user.role === "admin" ? (
        <p className="mt-1 text-sm text-gray-500">
          Looking for your master list?{" "}
          <Link href="/tasks" className="font-medium text-gray-500 underline hover:text-gray-700">
            /tasks
          </Link>
        </p>
      ) : null}

      <WorkdayInvites userId={user.id} />

      {!hasAny ? (
        <p className="mt-8 rounded-2xl border border-dashed border-gray-200 bg-white px-4 py-10 text-center text-sm text-gray-500">
          No jobs yet — you&apos;ll get a notification when something&apos;s
          assigned to you.
        </p>
      ) : (
        <div className="mt-5 space-y-6">
          <section>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
              Today
            </h2>
            {today.length === 0 ? (
              <p className="rounded-2xl border border-dashed border-gray-200 px-4 py-6 text-center text-sm text-gray-500">
                Nothing due today. Nice.
              </p>
            ) : (
              <ul className="space-y-3">
                {today.map((t) => (
                  <li key={t.id}>
                    <JobCard task={t} />
                  </li>
                ))}
              </ul>
            )}
          </section>

          {upcoming.length > 0 ? (
            <section>
              <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
                Up next
              </h2>
              <ul className="space-y-3">
                {upcoming.map((t) => (
                  <li key={t.id}>
                    <JobCard task={t} />
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {done.length > 0 ? (
            <section>
              <details className="group">
                <summary className="flex cursor-pointer list-none items-baseline justify-between gap-2 rounded-2xl border border-gray-200 bg-white px-4 py-3 shadow-sm">
                  <span className="text-sm font-semibold text-gray-700">
                    Recently done ({done.length})
                  </span>
                  <span className="text-sm font-bold text-green-700">
                    {doneTotalCents > 0 ? formatCents(doneTotalCents) : ""}
                    <span className="ml-2 inline-block text-gray-500 transition-transform group-open:rotate-180">
                      ▾
                    </span>
                  </span>
                </summary>
                <ul className="mt-3 space-y-3">
                  {done.map((t) => (
                    <li key={t.id}>
                      <JobCard task={t} />
                    </li>
                  ))}
                </ul>
              </details>
            </section>
          ) : null}
        </div>
      )}
    </main>
  );
}
