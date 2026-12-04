/**
 * Work Days (owner only): block a day + time window, stack backlog tasks
 * into it, and invite several people. Below the create form, one card per
 * work day shows responses, weather, and reschedule/cancel controls.
 */
import { redirect } from "next/navigation";

import { requireUser } from "@/lib/authz";
import { getAssignees } from "@/lib/teams";
import { getPlannableTasks, getWorkDays } from "@/lib/workdays";

import { CreateWorkDayForm } from "./create-form";
import { WorkdayCard } from "./workday-card";

export const metadata = { title: "Work Days — Stax" };

export default async function WorkDaysPage() {
  const user = await requireUser();
  if (user.role !== "admin") redirect("/jobs");

  const [workDays, plannableTasks, assignees] = await Promise.all([
    getWorkDays(),
    getPlannableTasks(user.id),
    getAssignees(),
  ]);

  return (
    <main className="w-full">
      <h1 className="text-xl font-bold tracking-tight text-gray-900">
        Work Days
      </h1>
      <p className="mt-1 text-sm text-gray-500">
        Block a day, stack the jobs, invite the crew.
      </p>

      <div className="mt-5">
        <CreateWorkDayForm
          tasks={plannableTasks}
          invitees={assignees.users}
        />
      </div>

      <div className="mt-6 space-y-4">
        {workDays.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-gray-200 bg-white px-4 py-10 text-center text-sm text-gray-500">
            No work days yet — plan one above.
          </p>
        ) : (
          workDays.map((day) => <WorkdayCard key={day.id} day={day} />)
        )}
      </div>
    </main>
  );
}
