"use client";

/**
 * Owner form for planning a work day: date + time window + message, a
 * scrollable checkbox list of backlog tasks to stack in, and invitee
 * checkbox chips.
 */
import { format } from "date-fns";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { formatCents } from "@/lib/task-types";
import type { WorkDayTask } from "@/lib/workdays";

import { createWorkDay } from "./actions";

type Invitee = { id: string; name: string | null; email: string | null };

export function CreateWorkDayForm({
  tasks,
  invitees,
}: {
  tasks: WorkDayTask[];
  invitees: Invitee[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const today = format(new Date(), "yyyy-MM-dd");
  const [date, setDate] = useState("");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [message, setMessage] = useState("");
  const [taskIds, setTaskIds] = useState<Set<string>>(new Set());
  const [inviteeIds, setInviteeIds] = useState<Set<string>>(new Set());

  function toggle(set: Set<string>, id: string): Set<string> {
    const next = new Set(set);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  }

  const totalCents = tasks
    .filter((t) => taskIds.has(t.id))
    .reduce((acc, t) => acc + (t.valueCents ?? 0), 0);

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!date) {
      setError("Pick a date");
      return;
    }
    if (inviteeIds.size === 0) {
      setError("Invite at least one person");
      return;
    }
    startTransition(async () => {
      const res = await createWorkDay({
        date,
        startTime: startTime || null,
        endTime: endTime || null,
        message: message.trim() || null,
        taskIds: [...taskIds],
        inviteeIds: [...inviteeIds],
      });
      if (res.ok) {
        setDate("");
        setStartTime("");
        setEndTime("");
        setMessage("");
        setTaskIds(new Set());
        setInviteeIds(new Set());
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <form
      onSubmit={onSubmit}
      className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
    >
      <h2 className="text-sm font-semibold text-gray-900">Plan a work day</h2>

      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-500">
            Date
          </span>
          <input
            type="date"
            value={date}
            min={today}
            required
            onChange={(e) => setDate(e.target.value)}
            className="w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-500">
            Start
          </span>
          <input
            type="time"
            value={startTime}
            onChange={(e) => setStartTime(e.target.value)}
            className="w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-500">
            End
          </span>
          <input
            type="time"
            value={endTime}
            onChange={(e) => setEndTime(e.target.value)}
            className="w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none"
          />
        </label>
      </div>

      <label className="mt-3 block">
        <span className="mb-1 block text-xs font-medium text-gray-500">
          Message (optional)
        </span>
        <input
          type="text"
          value={message}
          maxLength={2000}
          placeholder="Big yard cleanup — pizza after!"
          onChange={(e) => setMessage(e.target.value)}
          className="w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none"
        />
      </label>

      <div className="mt-4">
        <span className="mb-1 block text-xs font-medium text-gray-500">
          Jobs to stack in{" "}
          {taskIds.size > 0 ? (
            <span className="font-bold text-green-700">
              ({taskIds.size} · {formatCents(totalCents)})
            </span>
          ) : null}
        </span>
        {tasks.length === 0 ? (
          <p className="rounded-xl border border-dashed border-gray-200 px-3 py-4 text-center text-xs text-gray-500">
            No unassigned backlog jobs right now.
          </p>
        ) : (
          <ul className="max-h-56 space-y-1 overflow-y-auto rounded-xl border border-gray-200 p-2">
            {tasks.map((t) => (
              <li key={t.id}>
                <label className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 hover:bg-gray-50">
                  <input
                    type="checkbox"
                    checked={taskIds.has(t.id)}
                    onChange={() => setTaskIds((s) => toggle(s, t.id))}
                    className="size-4 shrink-0 accent-brand-600"
                  />
                  <span className="min-w-0 flex-1 truncate text-sm text-gray-800">
                    {t.title}
                  </span>
                  {t.valueCents != null ? (
                    <span className="shrink-0 text-xs font-bold text-green-700">
                      {formatCents(t.valueCents)}
                    </span>
                  ) : null}
                </label>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-4">
        <span className="mb-1 block text-xs font-medium text-gray-500">
          Invite
        </span>
        {invitees.length === 0 ? (
          <p className="text-xs text-gray-500">No workers to invite yet.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {invitees.map((p) => {
              const selected = inviteeIds.has(p.id);
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setInviteeIds((s) => toggle(s, p.id))}
                  aria-pressed={selected}
                  className={`rounded-full border px-3.5 py-2 text-sm font-medium transition-colors ${
                    selected
                      ? "border-brand-600 bg-brand-600 text-white"
                      : "border-gray-300 bg-white text-gray-700 hover:border-brand-600 hover:text-brand-600"
                  }`}
                >
                  {p.name ?? p.email ?? "Unknown"}
                </button>
              );
            })}
          </div>
        )}
      </div>

      {error ? (
        <p role="alert" className="mt-3 text-xs font-medium text-red-600">
          {error}
        </p>
      ) : null}

      <button
        type="submit"
        disabled={pending}
        className="mt-4 w-full rounded-xl bg-brand-600 px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
      >
        {pending ? "Creating…" : "Create work day"}
      </button>
    </form>
  );
}
