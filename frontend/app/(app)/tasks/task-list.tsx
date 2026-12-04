"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import type { TaskDTO, TaskStatus } from "@/lib/task-types";

import { bulkSetTaskStatus } from "./actions";
import { SwipeComplete } from "./swipe-complete";
import { TaskCardBody } from "./task-card";

/**
 * Gmail-style task list: a checkbox per row, select-all, and a bulk action bar
 * to apply one status (Done / Reopen) to everything selected. Swipe-to-complete
 * (mobile) still works per row; tapping a row opens it.
 */
export function TaskList({ tasks }: { tasks: TaskDTO[] }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const allIds = useMemo(() => tasks.map((t) => t.id), [tasks]);
  const allSelected = selected.size > 0 && selected.size === tasks.length;
  const someSelected = selected.size > 0;

  function toggle(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAll() {
    setSelected((prev) => (prev.size === tasks.length ? new Set() : new Set(allIds)));
  }

  function apply(status: TaskStatus) {
    if (selected.size === 0 || pending) return;
    setError(null);
    const ids = [...selected];
    startTransition(async () => {
      const res = await bulkSetTaskStatus(ids, status);
      if (res.ok) {
        setSelected(new Set());
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div className="space-y-2.5">
      {/* ----- Selection / bulk bar ----- */}
      <div className="flex items-center gap-3 px-1">
        <label className="flex items-center gap-2 text-xs text-gray-500">
          <input
            type="checkbox"
            checked={allSelected}
            ref={(el) => {
              if (el) el.indeterminate = someSelected && !allSelected;
            }}
            onChange={toggleAll}
            aria-label="Select all"
            className="size-4 rounded border-gray-300 text-brand-600 focus:ring-brand-500"
          />
          {someSelected ? `${selected.size} selected` : "Select"}
        </label>

        {someSelected ? (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => apply("done")}
              disabled={pending}
              className="rounded-lg bg-brand-600 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
            >
              {pending ? "Working…" : "Mark done"}
            </button>
            <button
              type="button"
              onClick={() => apply("backlog")}
              disabled={pending}
              className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 shadow-sm hover:bg-gray-50 disabled:opacity-60"
            >
              Reopen
            </button>
            <button
              type="button"
              onClick={() => setSelected(new Set())}
              disabled={pending}
              className="text-sm text-gray-500 hover:text-gray-700 disabled:opacity-60"
            >
              Clear
            </button>
          </div>
        ) : null}
      </div>

      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      ) : null}

      {/* ----- Rows ----- */}
      <ul className="space-y-2.5">
        {tasks.map((task) => {
          const isSel = selected.has(task.id);
          return (
            <li key={task.id}>
              <SwipeComplete taskId={task.id} status={task.status}>
                <div
                  className={
                    isSel
                      ? "flex items-start gap-2.5 rounded-2xl border border-brand-400 bg-brand-50/40 p-4 shadow-sm"
                      : "flex items-start gap-2.5 rounded-2xl border border-gray-200 bg-white p-4 shadow-sm transition-colors hover:border-brand-500/50"
                  }
                >
                  <input
                    type="checkbox"
                    checked={isSel}
                    onChange={() => toggle(task.id)}
                    aria-label={`Select "${task.title}"`}
                    className="mt-0.5 size-4 shrink-0 rounded border-gray-300 text-brand-600 focus:ring-brand-500"
                  />
                  <Link
                    href={`/tasks/${task.id}`}
                    className="flex min-w-0 flex-1 items-start gap-2.5"
                  >
                    <TaskCardBody task={task} />
                  </Link>
                </div>
              </SwipeComplete>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
