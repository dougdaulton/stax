/**
 * Family chores board. Visible only to the family circle (owner +
 * members of the built-in Family team). Open chores up top with big
 * check buttons, this week's done below, allowance tallies at the
 * bottom (owner sees everyone; members see their own).
 */
import { redirect } from "next/navigation";

import { requireUser } from "@/lib/authz";
import { getAllowanceTallies, getChores, isFamilyMember } from "@/lib/family";
import { formatCents } from "@/lib/task-types";

import { AddChore } from "./add-chore";
import { ChoreCard, DoneChoreCard } from "./chore-card";

export const metadata = { title: "Chores — Stax" };

export default async function ChoresPage() {
  const user = await requireUser();
  if (!(await isFamilyMember(user.id, user.role))) redirect("/dashboard");
  const isOwner = user.role === "admin";

  const [chores, tallies] = await Promise.all([
    getChores(),
    getAllowanceTallies(),
  ]);

  const open = chores.filter((c) => c.completedAt == null);
  const done = chores.filter((c) => c.completedAt != null);
  const myTally = tallies.find((t) => t.userId === user.id);

  return (
    <main className="w-full">
      <h1 className="text-xl font-bold tracking-tight text-gray-900">Chores</h1>

      <div className="mt-4">
        <AddChore />
      </div>

      <div className="mt-6 space-y-6">
        <section>
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
            To do
          </h2>
          {open.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-gray-200 bg-white px-4 py-8 text-center text-sm text-gray-500">
              All caught up — nothing to do. 🎉
            </p>
          ) : (
            <ul className="space-y-3">
              {open.map((chore) => (
                <li key={chore.id}>
                  <ChoreCard chore={chore} isOwner={isOwner} />
                </li>
              ))}
            </ul>
          )}
        </section>

        {done.length > 0 ? (
          <section>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
              Done this week
            </h2>
            <ul className="space-y-2">
              {done.map((chore) => (
                <li key={chore.id}>
                  <DoneChoreCard
                    chore={chore}
                    canUndo={isOwner || chore.completedByUserId === user.id}
                  />
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-gray-900">Allowance</h2>

          {isOwner ? (
            tallies.length === 0 ? (
              <p className="mt-2 text-sm text-gray-500">
                No allowance earned yet.
              </p>
            ) : (
              <ul className="mt-3 divide-y divide-gray-100">
                {tallies.map((t) => (
                  <li
                    key={t.userId}
                    className="flex items-baseline justify-between gap-3 py-2.5"
                  >
                    <span className="min-w-0 truncate text-sm font-medium text-gray-900">
                      {t.name ?? "Unnamed"}
                    </span>
                    <span className="shrink-0 text-sm text-gray-500">
                      <span className="font-bold text-green-700">
                        {formatCents(t.last30Cents)}
                      </span>{" "}
                      last 30 days
                      <span className="mx-1.5 text-gray-300">·</span>
                      {formatCents(t.totalCents)} all-time
                    </span>
                  </li>
                ))}
              </ul>
            )
          ) : (
            <p className="mt-2 text-sm text-gray-700">
              Your allowance:{" "}
              <span className="text-lg font-bold text-green-700">
                {formatCents(myTally?.last30Cents ?? 0)}
              </span>{" "}
              this month
              <span className="ml-2 text-xs text-gray-500">
                ({formatCents(myTally?.totalCents ?? 0)} all-time)
              </span>
            </p>
          )}

          <p className="mt-3 text-xs text-gray-500">
            Allowance is tracked here — payout is up to Mom &amp; Dad.
          </p>
        </section>
      </div>
    </main>
  );
}
