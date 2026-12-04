"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import {
  assignTask,
  splitTeamTask,
  unassignTask,
} from "@/app/(app)/tasks/assign-actions";
import type { TaskDTO } from "@/lib/task-types";
import type { AssigneeOptions, TeamMemberDTO } from "@/lib/teams";

const inputCls =
  "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

export function AssignPanel({
  task,
  assignees,
  teamMembers = [],
}: {
  task: TaskDTO;
  assignees: AssigneeOptions;
  teamMembers?: TeamMemberDTO[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [splitting, setSplitting] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const isAssigned =
    task.assignedToUserId != null || task.assignedTeamId != null;
  const isTeam = task.assignedTeamId != null;

  function toggleMember(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function onSplit() {
    if (selected.size === 0) return;
    setError(null);
    startTransition(async () => {
      const res = await splitTeamTask(task.id, [...selected]);
      if (res.ok) {
        // The original team task is gone — go back to the list.
        router.push("/tasks");
      } else {
        setError(res.error);
      }
    });
  }

  function handleUnassign() {
    setError(null);
    startTransition(async () => {
      const res = await unassignTask(task.id);
      if (res.ok) {
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const fd = new FormData(event.currentTarget);

    const assignee = String(fd.get("assignee") ?? "");
    if (!assignee) {
      setError("Pick a person or team");
      return;
    }
    const [kind, assigneeId] = assignee.split(":");

    const valueStr = String(fd.get("value") ?? "").trim();
    let valueCents: number | null = null;
    if (valueStr !== "") {
      const dollars = Number(valueStr);
      if (!Number.isFinite(dollars) || dollars < 0) {
        setError("Value must be a positive dollar amount");
        return;
      }
      valueCents = Math.round(dollars * 100);
    }

    const dueDate = String(fd.get("dueDate") ?? "") || null;
    const instructions = String(fd.get("instructions") ?? "").trim() || null;
    const photoRequired = fd.get("photoRequired") === "on";

    startTransition(async () => {
      const res = await assignTask({
        taskId: task.id,
        ...(kind === "u" ? { userId: assigneeId } : { teamId: assigneeId }),
        valueCents,
        dueDate,
        instructions,
        photoRequired,
      });
      if (res.ok) {
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="mb-3 text-base font-semibold text-gray-900">Assignment</h2>

      {error ? (
        <p
          role="alert"
          className="mb-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      ) : null}

      {isAssigned ? (
        <div>
          <div className="flex items-center justify-between gap-3">
            <p className="text-sm text-gray-700">
              Assigned to{" "}
              <span className="font-semibold text-gray-900">
                {task.assigneeName ??
                  (task.assignedTeamId ? "a team" : "someone")}
              </span>
            </p>
            <button
              type="button"
              disabled={pending}
              onClick={handleUnassign}
              className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 shadow-sm hover:bg-gray-50 disabled:opacity-60"
            >
              {pending ? "Unassigning…" : "Unassign"}
            </button>
          </div>

          {isTeam && teamMembers.length > 0 ? (
            <div className="mt-3 border-t border-gray-100 pt-3">
              {!splitting ? (
                <button
                  type="button"
                  onClick={() => setSplitting(true)}
                  className="rounded-lg border border-brand-200 bg-brand-50 px-3 py-2 text-sm font-medium text-brand-700 hover:bg-brand-100"
                >
                  Split to individuals
                </button>
              ) : (
                <div className="space-y-2">
                  <p className="text-xs text-gray-500">
                    Give this task to specific members individually. Everyone you
                    pick gets their own copy; the rest of the team drops it.
                  </p>
                  <ul className="space-y-1">
                    {teamMembers.map((m) => (
                      <li key={m.id}>
                        <label className="flex items-center gap-2 text-sm text-gray-700">
                          <input
                            type="checkbox"
                            checked={selected.has(m.id)}
                            onChange={() => toggleMember(m.id)}
                            className="size-4 rounded border-gray-300 text-brand-600 focus:ring-brand-500"
                          />
                          {m.name ?? m.email ?? "Member"}
                        </label>
                      </li>
                    ))}
                  </ul>
                  <div className="flex items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={onSplit}
                      disabled={pending || selected.size === 0}
                      className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
                    >
                      {pending
                        ? "Splitting…"
                        : `Split to ${selected.size || ""} ${
                            selected.size === 1 ? "person" : "people"
                          }`.trim()}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setSplitting(false);
                        setSelected(new Set());
                      }}
                      disabled={pending}
                      className="text-sm font-medium text-gray-500 hover:text-gray-700 disabled:opacity-60"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : null}
        </div>
      ) : assignees.users.length === 0 && assignees.teams.length === 0 ? (
        <p className="text-sm text-gray-500">
          No workers or teams yet — invite someone from the dashboard first.
        </p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-3">
          <select
            name="assignee"
            required
            defaultValue=""
            className={inputCls}
          >
            <option value="" disabled>
              Assign to…
            </option>
            {assignees.users.length ? (
              <optgroup label="People">
                {assignees.users.map((u) => (
                  <option key={u.id} value={`u:${u.id}`}>
                    {u.name ?? u.email ?? "Unnamed"}
                  </option>
                ))}
              </optgroup>
            ) : null}
            {assignees.teams.length ? (
              <optgroup label="Teams">
                {assignees.teams.map((t) => (
                  <option key={t.id} value={`t:${t.id}`}>
                    {t.name} ({t.memberCount}{" "}
                    {t.memberCount === 1 ? "member" : "members"})
                  </option>
                ))}
              </optgroup>
            ) : null}
          </select>

          <div className="flex gap-2">
            <div className="flex-1">
              <label
                htmlFor="assign-value"
                className="mb-1 block text-xs font-medium text-gray-500"
              >
                Value ($)
              </label>
              <input
                id="assign-value"
                name="value"
                type="number"
                inputMode="decimal"
                min="0"
                step="0.01"
                placeholder="0.00"
                defaultValue={
                  task.valueCents != null
                    ? (task.valueCents / 100).toFixed(2)
                    : ""
                }
                className={inputCls}
              />
            </div>
            <div className="flex-1">
              <label
                htmlFor="assign-due"
                className="mb-1 block text-xs font-medium text-gray-500"
              >
                Due date
              </label>
              <input
                id="assign-due"
                name="dueDate"
                type="date"
                defaultValue={task.dueDate ?? ""}
                className={inputCls}
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="assign-instructions"
              className="mb-1 block text-xs font-medium text-gray-500"
            >
              Instructions (added to the worker&apos;s copy)
            </label>
            <textarea
              id="assign-instructions"
              name="instructions"
              rows={3}
              placeholder="Anything they should know…"
              className={inputCls}
            />
          </div>

          <label className="flex items-center gap-2 text-sm text-gray-700">
            <input
              type="checkbox"
              name="photoRequired"
              defaultChecked={task.photoRequired}
              className="size-4 rounded border-gray-300 text-brand-600 focus:ring-brand-500"
            />
            Photo proof required
          </label>

          <button
            type="submit"
            disabled={pending}
            className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
          >
            {pending ? "Assigning…" : "Assign"}
          </button>
        </form>
      )}
    </div>
  );
}
