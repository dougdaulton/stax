import { format, parseISO } from "date-fns";
import Link from "next/link";

import { Badge, type BadgeTone } from "@/components/badge-ui";
import { DayOfWeekStrip, QuietedSubline, UrgentPill } from "@/components/urgency-ui";
import { recurrenceLabel } from "@/lib/recurrence";
import { TASK_COLOR_META } from "@/lib/task-colors";
import {
  formatCents,
  type Priority,
  type TaskDTO,
  type TaskStatus,
} from "@/lib/task-types";
import { CLOSED_STATUSES, computeUrgency, lateLabel } from "@/lib/urgency";

import { QuietButton } from "./quiet-button";
import { SwipeComplete } from "./swipe-complete";
import { TaskCheckbox } from "./task-checkbox";
import { TaskColorPicker } from "./task-color-picker";
import { tagChipStyle } from "@/lib/tag-style";

const PRIORITY_DOT: Record<Priority, string> = {
  p1: "bg-red-500",
  p2: "bg-amber-500",
  p3: "bg-gray-400",
};

const STATUS_LABEL: Record<TaskStatus, string> = {
  backlog: "Backlog",
  assigned: "Assigned",
  in_progress: "In progress",
  done: "Done",
  verified: "Verified",
  paid: "Paid",
};

const STATUS_TONE: Record<TaskStatus, BadgeTone> = {
  backlog: "neutral",
  assigned: "brand",
  in_progress: "amber",
  done: "green",
  verified: "green",
  paid: "brand",
};

export function PriorityDot({ priority }: { priority: Priority }) {
  return (
    <span
      title={`Priority ${priority}`}
      className={`mt-1.5 inline-block size-2 shrink-0 rounded-full ${PRIORITY_DOT[priority]}`}
    />
  );
}

export function StatusBadge({ status }: { status: TaskStatus }) {
  return <Badge tone={STATUS_TONE[status]}>{STATUS_LABEL[status]}</Badge>;
}

/** Overdue check (dueDate strictly in the past, not closed) — used by /jobs
 * and the task detail page. Uses the backend's urgency (household time zone)
 * when the task carries it; falls back to lib/urgency.ts for partial objects. */
export function isOverdue(
  task: Pick<TaskDTO, "dueDate" | "status"> & Partial<Pick<TaskDTO, "urgency">>
): boolean {
  const tier =
    task.urgency?.tier ??
    computeUrgency({
      dueDate: task.dueDate,
      status: task.status,
      quietedOn: null,
      closedStatuses: CLOSED_STATUSES,
    }).tier;
  return tier === "late-1" || tier === "late-3";
}

export function formatDueDate(dueDate: string): string {
  return format(parseISO(dueDate), "MMM d");
}

/** Presentational inner of a task card (priority dot + title + badges + meta).
 * Shared by the single TaskCard and the selectable TaskList row. */
export function TaskCardBody({ task }: { task: TaskDTO }) {
  const urgency = task.urgency;
  const done = CLOSED_STATUSES.includes(task.status);
  // "Loud" late styling is suppressed for the current calendar day only when
  // quieted — the tier itself doesn't change, just how it renders.
  const loud = !urgency.isQuietedToday;

  return (
    <>
      {task.color ? (
        <span
          title={`Color: ${TASK_COLOR_META[task.color].label}`}
          className={`mt-1 inline-block size-2.5 shrink-0 rounded-sm ${TASK_COLOR_META[task.color].swatch}`}
        />
      ) : null}
      <PriorityDot priority={task.priority} />
      <div className="min-w-0 flex-1">
        {task.urgent ? (
          <div className="mb-1">
            <UrgentPill />
          </div>
        ) : null}

        <div className="flex items-baseline justify-between gap-2">
          <h3
            className={
              done
                ? "truncate text-sm font-semibold text-gray-500 line-through"
                : "truncate text-sm font-semibold text-gray-900"
            }
          >
            {task.title}
          </h3>
          {task.valueCents != null ? (
            <span className="shrink-0 text-sm font-bold text-green-700">
              {formatCents(task.valueCents)}
            </span>
          ) : null}
        </div>

        <div className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1">
          <StatusBadge status={task.status} />
          {urgency.tier === "due-today" ? (
            <Badge tone="amber">Due today</Badge>
          ) : null}
          {urgency.tier === "late-3" ? (
            <Badge tone={loud ? "danger-strong" : "muted"}>
              {lateLabel(urgency.daysLate)}
            </Badge>
          ) : null}
          {task.category ? (
            <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-600">
              {task.category}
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

        <div className="mt-1.5 flex items-center gap-3 text-xs text-gray-500">
          {task.dueDate ? (
            <span
              className={
                urgency.tier === "late-1"
                  ? loud
                    ? "font-semibold text-red-600"
                    : "font-medium text-gray-500"
                  : undefined
              }
            >
              Due {formatDueDate(task.dueDate)}
              {urgency.tier === "late-1"
                ? ` · ${lateLabel(urgency.daysLate)}`
                : ""}
            </span>
          ) : null}
          {task.recurrenceRule ? (
            <span title="Recurring">↻ {recurrenceLabel(task.recurrenceRule)}</span>
          ) : null}
          {task.assigneeName ? <span>{task.assigneeName}</span> : null}
          <span className="ml-auto text-xs text-gray-500" title="Priority score">
            {task.score}
          </span>
        </div>

        {task.quietedOn ? <QuietedSubline quietedOn={task.quietedOn} /> : null}

        {urgency.tier === "on-track" &&
        task.daysOfWeek &&
        task.daysOfWeek.length > 0 ? (
          <DayOfWeekStrip daysOfWeek={task.daysOfWeek} />
        ) : null}
      </div>
    </>
  );
}

export function TaskCard({ task }: { task: TaskDTO }) {
  const urgency = task.urgency;
  const loud = !urgency.isQuietedToday;
  const isLate = urgency.tier === "late-1" || urgency.tier === "late-3";

  // The urgency border takes visual precedence over the user's chosen label
  // color: late-1 renders on the opposite (right) edge from the color
  // stripe (left), and late-3's full box suppresses the stripe entirely
  // since the whole card is already the urgency signal.
  const colorStripe =
    task.color && urgency.tier !== "late-3"
      ? `border-l-4 ${TASK_COLOR_META[task.color].stripe}`
      : "";

  let urgencyCls = "border border-gray-200 hover:border-brand-500/50";
  if (urgency.tier === "late-3") {
    urgencyCls = loud
      ? "border-2 border-red-400 bg-red-50"
      : "border-2 border-gray-300";
  } else if (urgency.tier === "late-1") {
    urgencyCls = loud
      ? "border border-gray-200 border-r-4 border-r-red-400"
      : "border border-gray-200 border-r-4 border-r-gray-300";
  }

  return (
    <SwipeComplete taskId={task.id} status={task.status}>
      <div
        className={`flex items-start gap-2.5 rounded-2xl bg-white p-4 shadow-sm transition-colors ${urgencyCls} ${colorStripe}`}
      >
        <TaskCheckbox taskId={task.id} status={task.status} />
        <Link
          href={`/tasks/${task.id}`}
          className="flex min-w-0 flex-1 items-start gap-2.5"
        >
          <TaskCardBody task={task} />
        </Link>
        <div className="flex shrink-0 flex-col items-end gap-1.5">
          <TaskColorPicker taskId={task.id} color={task.color} />
          {isLate ? <QuietButton taskId={task.id} /> : null}
        </div>
      </div>
    </SwipeComplete>
  );
}
