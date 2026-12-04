/**
 * Phone-first job card for the worker's board. Reuses the house task-card
 * primitives (priority dot, status badge, due formatting) but leads with
 * the payout value — that's what workers care about.
 */
import Link from "next/link";

import {
  formatDueDate,
  isOverdue,
  PriorityDot,
  StatusBadge,
} from "@/app/(app)/tasks/task-card";
import { formatCents, type TaskDTO } from "@/lib/task-types";
import { tagChipStyle } from "@/lib/tag-style";

export function JobCard({ task }: { task: TaskDTO }) {
  const overdue = isOverdue(task);

  return (
    <Link
      href={`/jobs/${task.id}`}
      className="block rounded-2xl border border-gray-200 bg-white p-4 shadow-sm transition-colors hover:border-brand-500/50 active:bg-gray-50"
    >
      <div className="flex items-start gap-2.5">
        <PriorityDot priority={task.priority} />
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-2">
            <h3 className="truncate text-sm font-semibold text-gray-900">
              {task.title}
            </h3>
            {task.valueCents != null ? (
              <span className="shrink-0 text-lg font-bold text-green-700">
                {formatCents(task.valueCents)}
              </span>
            ) : null}
          </div>

          <div className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1">
            <StatusBadge status={task.status} />
            {task.photoRequired ? (
              <span
                title="Proof photo required"
                className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700"
              >
                📷 Photo required
              </span>
            ) : null}
            {task.tags.map((tag) => (
              <span
                key={tag.id}
                className="rounded-full px-2 py-0.5 text-xs font-medium"
                style={tagChipStyle(tag.color)}
              >
                #{tag.name}
              </span>
            ))}
          </div>

          {task.dueDate ? (
            <p className="mt-1.5 text-xs text-gray-500">
              <span
                className={overdue ? "font-semibold text-red-600" : undefined}
              >
                Due {formatDueDate(task.dueDate)}
                {overdue ? " (overdue)" : ""}
              </span>
            </p>
          ) : null}
        </div>
      </div>
    </Link>
  );
}
