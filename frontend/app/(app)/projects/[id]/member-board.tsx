"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTransition } from "react";

import { completeJob, reopenJob } from "@/app/(app)/jobs/actions";
import { Badge } from "@/components/badge-ui";
import type { DepEdge } from "@/lib/dependencies";
import type { ProjectDTO } from "@/lib/projects";
import type { TaskDTO, TaskStatus } from "@/lib/task-types";

import { TaskCardBody } from "../../tasks/task-card";

type MyCopy = { id: string; status: TaskStatus };

const DONE: TaskStatus[] = ["done", "verified", "paid"];

/** Check off / reopen one of MY tasks within a project (routes through the
 * worker job actions on my linked copy, which mirror back to the master). */
function MyTaskCheckbox({ copy }: { copy: MyCopy }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const checked = DONE.includes(copy.status);
  const locked = copy.status === "verified" || copy.status === "paid";

  function toggle(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (pending || locked) return;
    startTransition(async () => {
      const res = checked ? await reopenJob(copy.id) : await completeJob(copy.id);
      if (res.ok) router.refresh();
    });
  }

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={pending || locked}
      aria-pressed={checked}
      aria-label={checked ? "Mark not done" : "Mark done"}
      title={
        locked
          ? "Verified/paid — managed by your admin"
          : checked
            ? "Mark not done"
            : "Mark done"
      }
      className={
        checked
          ? "relative mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-md border border-green-500 bg-green-500 text-xs font-bold text-white before:absolute before:-inset-2 before:content-[''] disabled:opacity-70"
          : "relative mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-md border border-gray-300 bg-white text-xs text-transparent hover:border-brand-500 before:absolute before:-inset-2 before:content-[''] disabled:opacity-60"
      }
    >
      {checked ? "✓" : ""}
    </button>
  );
}

/**
 * Read-only project board for a member: they see the whole project, and tasks
 * assigned to them (in `myCopies`, keyed by master task id) get a check-off
 * control plus a link into the job.
 */
export function MemberProjectBoard({
  project,
  tasks,
  myCopies,
  dependencies,
}: {
  project: ProjectDTO;
  tasks: TaskDTO[];
  myCopies: Record<string, MyCopy>;
  dependencies: DepEdge[];
}) {
  const statusById = new Map(tasks.map((t) => [t.id, t.status]));
  const blockedCount = (taskId: string) =>
    dependencies
      .filter((e) => e.taskId === taskId)
      .filter((e) => !DONE.includes(statusById.get(e.dependsOnTaskId) ?? "backlog"))
      .length;

  return (
    <main className="w-full">
      <Link
        href="/projects"
        className="mb-3 inline-block text-sm text-brand-600 hover:text-brand-700"
      >
        ← Projects
      </Link>

      <header className="mb-5">
        <div className="flex items-center gap-2">
          <span className="text-xl leading-none">
            {project.type === "workday" ? "📅" : "📁"}
          </span>
          <h1 className="truncate text-xl font-bold tracking-tight text-gray-900">
            {project.name}
          </h1>
        </div>
        <p className="mt-0.5 text-sm text-gray-500">
          {project.type === "workday" ? "Work Day" : "Project"} ·{" "}
          {tasks.length} {tasks.length === 1 ? "task" : "tasks"}
        </p>
      </header>

      {tasks.length === 0 ? (
        <div className="rounded-2xl border border-gray-200 bg-white p-8 text-center shadow-sm">
          <p className="text-sm font-medium text-gray-600">
            No tasks in this project yet
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {tasks.map((task) => {
            const mine = myCopies[task.id];
            const blocked = blockedCount(task.id);
            return (
              <li
                key={task.id}
                className={
                  mine
                    ? "flex items-start gap-2.5 rounded-2xl border border-brand-200 bg-white p-4 shadow-sm"
                    : "flex items-start gap-2.5 rounded-2xl border border-gray-200 bg-white p-4 opacity-80 shadow-sm"
                }
              >
                {mine ? (
                  <MyTaskCheckbox copy={mine} />
                ) : (
                  <span className="mt-0.5 size-5 shrink-0" aria-hidden />
                )}
                {mine ? (
                  <Link
                    href={`/jobs/${mine.id}`}
                    className="flex min-w-0 flex-1 items-start gap-2.5"
                  >
                    <TaskCardBody task={task} />
                  </Link>
                ) : (
                  <div className="flex min-w-0 flex-1 items-start gap-2.5">
                    <TaskCardBody task={task} />
                  </div>
                )}
                {blocked > 0 ? (
                  <Badge tone="amber" className="shrink-0">
                    Blocked by {blocked}
                  </Badge>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}
