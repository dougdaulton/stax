import { format, parseISO } from "date-fns";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { requireUser } from "@/lib/authz";
import { recurrenceLabel } from "@/lib/recurrence";
import { getCategories, getTaskById } from "@/lib/task-queries";
import { formatCents } from "@/lib/task-types";
import { getAssignees, getTeamMembers } from "@/lib/teams";

import { StatusButtons } from "../status-buttons";
import { AssignPanel } from "./assign-panel";
import {
  formatDueDate,
  isOverdue,
  PriorityDot,
  StatusBadge,
} from "../task-card";
import { DeleteTaskButton, TaskEditForm } from "../task-edit-form";

export default async function TaskDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const user = await requireUser();
  if (user.role !== "admin") redirect("/dashboard");

  const { id } = await params;
  const [task, categories, assignees] = await Promise.all([
    getTaskById(user, id),
    getCategories(user),
    getAssignees(),
  ]);
  if (!task) notFound();

  const teamMembers = task.assignedTeamId
    ? await getTeamMembers(task.assignedTeamId)
    : [];

  const overdue = isOverdue(task);

  return (
    <main className="w-full">
      <Link
        href="/tasks"
        className="mb-4 inline-block text-sm font-medium text-brand-600 hover:text-brand-700"
      >
        &larr; Back to tasks
      </Link>

      <div className="space-y-4">
        <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <div className="flex items-start gap-2.5">
            <PriorityDot priority={task.priority} />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <h1 className="text-lg font-bold tracking-tight text-gray-900">
                  {task.title}
                </h1>
                {task.valueCents != null ? (
                  <span className="shrink-0 text-base font-bold text-green-700">
                    {formatCents(task.valueCents)}
                  </span>
                ) : null}
              </div>

              <div className="mt-2 flex flex-wrap items-center gap-x-1.5 gap-y-1">
                <StatusBadge status={task.status} />
                {task.category ? (
                  <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-600">
                    {task.category}
                  </span>
                ) : null}
                {task.tags.map((tag) => (
                  <span
                    key={tag.id}
                    className="rounded-full px-2 py-0.5 text-xs font-medium"
                    style={{
                      backgroundColor: `${tag.color}26`,
                      color: tag.color,
                    }}
                  >
                    #{tag.name}
                  </span>
                ))}
              </div>

              <dl className="mt-3 space-y-1 text-sm text-gray-600">
                {task.dueDate ? (
                  <div className="flex gap-2">
                    <dt className="text-gray-500">Due</dt>
                    <dd
                      className={
                        overdue ? "font-semibold text-red-600" : undefined
                      }
                    >
                      {formatDueDate(task.dueDate)}
                      {overdue ? " (overdue)" : ""}
                    </dd>
                  </div>
                ) : null}
                {task.recurrenceRule ? (
                  <div className="flex gap-2">
                    <dt className="text-gray-500">Repeats</dt>
                    <dd>↻ {recurrenceLabel(task.recurrenceRule)}</dd>
                  </div>
                ) : null}
                {task.assigneeName ? (
                  <div className="flex gap-2">
                    <dt className="text-gray-500">Assigned to</dt>
                    <dd>{task.assigneeName}</dd>
                  </div>
                ) : null}
                {task.photoRequired ? (
                  <div className="flex gap-2">
                    <dt className="text-gray-500">Proof</dt>
                    <dd>Photo required</dd>
                  </div>
                ) : null}
                {task.notes ? (
                  <div className="flex gap-2">
                    <dt className="text-gray-500">Notes</dt>
                    <dd className="whitespace-pre-wrap">{task.notes}</dd>
                  </div>
                ) : null}
                <div className="flex gap-2">
                  <dt className="text-gray-500">Created</dt>
                  <dd>{format(parseISO(task.createdAt), "MMM d, yyyy")}</dd>
                </div>
                {task.completedAt ? (
                  <div className="flex gap-2">
                    <dt className="text-gray-500">Completed</dt>
                    <dd>{format(parseISO(task.completedAt), "MMM d, yyyy")}</dd>
                  </div>
                ) : null}
              </dl>

              <p
                className="mt-2 text-right text-xs text-gray-500"
                title="Priority score"
              >
                Score {task.score}
              </p>
            </div>
          </div>
        </div>

        <StatusButtons taskId={task.id} status={task.status} />

        <AssignPanel
          task={task}
          assignees={assignees}
          teamMembers={teamMembers}
        />

        <TaskEditForm task={task} categories={categories} />

        <DeleteTaskButton taskId={task.id} />
      </div>
    </main>
  );
}
