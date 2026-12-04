"use client";

/**
 * Chore cards for the family board. ChoreCard = open chore with a big
 * round check button (optimistic strike-through while completing).
 * DoneChoreCard = muted "done this week" row with who/when/value and a
 * small undo for the completer (10-minute window, server-enforced) or
 * the owner.
 */
import { format, parseISO } from "date-fns";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Badge } from "@/components/badge-ui";
import { DayOfWeekStrip, QuietedSubline, UrgentPill } from "@/components/urgency-ui";
import type { ChoreDTO } from "@/lib/family";
import { recurrenceLabel } from "@/lib/recurrence";
import { formatCents } from "@/lib/task-types";
import { CLOSED_STATUSES, computeUrgency, lateLabel } from "@/lib/urgency";

import {
  completeChore,
  deleteChore,
  quietChore,
  setChoreUrgent,
  undoChore,
} from "./actions";
import { tagChipStyle } from "@/lib/tag-style";

function ErrorNote({ message }: { message: string }) {
  return (
    <p role="alert" className="mt-2 text-xs font-medium text-red-600">
      {message}
    </p>
  );
}

/** Small "Quiet for today" action — suppresses loud late-styling for the
 * current calendar day only (see lib/urgency.ts). Doesn't mark the chore done. */
function QuietChoreButton({ choreId }: { choreId: string }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  function onClick() {
    if (pending) return;
    startTransition(async () => {
      const res = await quietChore(choreId);
      if (res.ok) router.refresh();
    });
  }

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={pending}
      className="shrink-0 rounded-full border border-gray-200 bg-white px-2 py-0.5 text-[11px] font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-60"
    >
      {pending ? "Quieting…" : "Quiet for today"}
    </button>
  );
}

/** Inline urgent toggle — the quick-edit surface for chores (no dedicated
 * edit page exists, unlike tasks' task-edit-form.tsx). */
function ChoreUrgentToggle({
  choreId,
  urgent,
}: {
  choreId: string;
  urgent: boolean;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  function onClick() {
    if (pending) return;
    startTransition(async () => {
      const res = await setChoreUrgent(choreId, !urgent);
      if (res.ok) router.refresh();
    });
  }

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={pending}
      aria-pressed={urgent}
      title={urgent ? "Unmark urgent" : "Mark urgent"}
      className={
        urgent
          ? "shrink-0 rounded-full border border-red-300 bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-700 disabled:opacity-60"
          : "shrink-0 rounded-full border border-gray-200 bg-white px-2 py-0.5 text-[11px] font-medium text-gray-500 hover:bg-gray-100 disabled:opacity-60"
      }
    >
      Urgent
    </button>
  );
}

export function ChoreCard({
  chore,
  isOwner,
}: {
  chore: ChoreDTO;
  isOwner: boolean;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const urgency = computeUrgency({
    dueDate: chore.dueDate,
    status: chore.status,
    quietedOn: chore.quietedOn,
    closedStatuses: CLOSED_STATUSES,
  });
  const loud = !urgency.isQuietedToday;
  const isLate = urgency.tier === "late-1" || urgency.tier === "late-3";

  let urgencyCls = "border border-gray-200";
  if (urgency.tier === "late-3") {
    urgencyCls = loud
      ? "border-2 border-red-400 bg-red-50"
      : "border-2 border-gray-300";
  } else if (urgency.tier === "late-1") {
    urgencyCls = loud
      ? "border border-gray-200 border-l-4 border-l-red-400"
      : "border border-gray-200 border-l-4 border-l-gray-300";
  }

  function onComplete() {
    setError(null);
    startTransition(async () => {
      const res = await completeChore(chore.id);
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  function onDelete() {
    if (!window.confirm(`Delete chore "${chore.title}"?`)) return;
    setError(null);
    startTransition(async () => {
      const res = await deleteChore(chore.id);
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  return (
    <div
      className={`rounded-2xl bg-white p-4 shadow-sm transition-opacity ${urgencyCls} ${
        pending ? "opacity-50" : ""
      }`}
    >
      {chore.urgent ? (
        <div className="mb-1.5">
          <UrgentPill />
        </div>
      ) : null}

      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline gap-2">
            <h3
              className={`min-w-0 truncate text-sm font-semibold text-gray-900 ${
                pending ? "line-through" : ""
              }`}
            >
              {chore.title}
            </h3>
            {chore.valueCents != null ? (
              <span className="shrink-0 rounded-full bg-green-50 px-2 py-0.5 text-xs font-bold text-green-700">
                {formatCents(chore.valueCents)}
              </span>
            ) : null}
          </div>

          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-gray-500">
            {urgency.tier === "due-today" ? (
              <Badge tone="amber">Due today</Badge>
            ) : null}
            {urgency.tier === "late-3" ? (
              <Badge tone={loud ? "danger-strong" : "muted"}>
                {lateLabel(urgency.daysLate)}
              </Badge>
            ) : null}
            {chore.dueDate ? (
              <span
                className={
                  urgency.tier === "late-1"
                    ? loud
                      ? "font-semibold text-red-600"
                      : "font-medium text-gray-500"
                    : undefined
                }
              >
                Due {format(parseISO(chore.dueDate), "MMM d")}
                {urgency.tier === "late-1"
                  ? ` · ${lateLabel(urgency.daysLate)}`
                  : ""}
              </span>
            ) : null}
            {chore.recurrenceRule ? (
              <span title="Recurring">
                ↻ {recurrenceLabel(chore.recurrenceRule)}
              </span>
            ) : null}
            {chore.tags.map((tag) => (
              <span
                key={tag.id}
                className="rounded-full px-2 py-0.5 font-medium"
                style={tagChipStyle(tag.color)}
              >
                #{tag.name}
              </span>
            ))}
          </div>

          {chore.quietedOn ? <QuietedSubline quietedOn={chore.quietedOn} /> : null}

          {urgency.tier === "on-track" &&
          chore.daysOfWeek &&
          chore.daysOfWeek.length > 0 ? (
            <DayOfWeekStrip daysOfWeek={chore.daysOfWeek} />
          ) : null}

          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            <ChoreUrgentToggle choreId={chore.id} urgent={chore.urgent} />
            {isLate ? <QuietChoreButton choreId={chore.id} /> : null}
          </div>

          {error ? <ErrorNote message={error} /> : null}
        </div>

        {isOwner ? (
          <button
            type="button"
            disabled={pending}
            onClick={onDelete}
            aria-label={`Delete ${chore.title}`}
            className="shrink-0 rounded-full px-1.5 py-0.5 text-lg leading-none text-gray-500 hover:text-red-600 disabled:opacity-60"
          >
            &times;
          </button>
        ) : null}

        <button
          type="button"
          disabled={pending}
          onClick={onComplete}
          aria-label={`Mark ${chore.title} done`}
          className="flex size-12 shrink-0 items-center justify-center rounded-full border-2 border-brand-600 text-xl font-bold text-brand-600 transition-colors hover:bg-brand-50 active:bg-brand-600 active:text-white disabled:opacity-60"
        >
          ✓
        </button>
      </div>
    </div>
  );
}

export function DoneChoreCard({
  chore,
  canUndo,
}: {
  chore: ChoreDTO;
  canUndo: boolean;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function onUndo() {
    setError(null);
    startTransition(async () => {
      const res = await undoChore(chore.id);
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  return (
    <div className="rounded-2xl border border-gray-100 bg-gray-50 px-4 py-3">
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-gray-500 line-through">
            {chore.title}
          </p>
          <p className="mt-0.5 text-xs text-gray-500">
            {chore.completedByName ?? "Someone"}
            {chore.completedAt
              ? ` · ${format(parseISO(chore.completedAt), "EEE MMM d")}`
              : ""}
          </p>
          {error ? <ErrorNote message={error} /> : null}
        </div>
        {chore.valueCents != null ? (
          <span className="shrink-0 text-sm font-bold text-green-700">
            {formatCents(chore.valueCents)}
          </span>
        ) : null}
        {canUndo ? (
          <button
            type="button"
            disabled={pending}
            onClick={onUndo}
            className="shrink-0 rounded-lg border border-gray-200 bg-white px-2.5 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-60"
          >
            {pending ? "Undoing…" : "Undo"}
          </button>
        ) : null}
      </div>
    </div>
  );
}
