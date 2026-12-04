"use client";

/**
 * THE POOL board (worker view). Phone-first multi-select: tap cards to
 * toggle, then a sticky bottom bar opens an inline confirm with an
 * optional message before sending the claim.
 *
 * Also exports MyClaimBanner — the "request sent, waiting on approval"
 * card with a Cancel button — so the page stays a server component.
 */
import { format, parseISO } from "date-fns";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { ClaimDTO } from "@/lib/pool";
import { formatCents, type TaskDTO } from "@/lib/task-types";

import { cancelClaim, claimTasks } from "./actions";
import { tagChipStyle } from "@/lib/tag-style";

const DAY_MS = 86_400_000;

/** Due within 3 days (or overdue) → amber. */
function isDueSoon(dueDate: string): boolean {
  const daysUntil =
    (new Date(dueDate + "T12:00:00").getTime() - Date.now()) / DAY_MS;
  return daysUntil <= 3;
}

function ErrorNote({ message }: { message: string }) {
  return (
    <p role="alert" className="mt-2 text-xs font-medium text-red-600">
      {message}
    </p>
  );
}

// ---------- My pending claim banner ----------

export function MyClaimBanner({ claim }: { claim: ClaimDTO }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function onCancel() {
    setError(null);
    startTransition(async () => {
      const res = await cancelClaim(claim.id);
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  const n = claim.tasks.length;

  return (
    <div className="mt-4 rounded-2xl border border-brand-200 bg-brand-50 p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-brand-700">
            Request sent — waiting on approval
          </p>
          <p className="mt-1 text-sm text-gray-700">
            {n} job{n === 1 ? "" : "s"}
            {claim.totalCents > 0 ? ` · ${formatCents(claim.totalCents)}` : ""}
          </p>
          <ul className="mt-1.5 space-y-0.5">
            {claim.tasks.map((t) => (
              <li key={t.id} className="truncate text-xs text-gray-600">
                {t.title}
                {t.valueCents != null ? ` — ${formatCents(t.valueCents)}` : ""}
              </li>
            ))}
          </ul>
          {claim.message ? (
            <p className="mt-2 border-l-2 border-brand-200 pl-2 text-xs italic text-gray-500">
              &ldquo;{claim.message}&rdquo;
            </p>
          ) : null}
          {error ? <ErrorNote message={error} /> : null}
        </div>
        <button
          type="button"
          disabled={pending}
          onClick={onCancel}
          className="shrink-0 rounded-xl border border-gray-300 bg-white px-3.5 py-2.5 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-60"
        >
          {pending ? "Cancelling…" : "Cancel"}
        </button>
      </div>
    </div>
  );
}

// ---------- Pool job card ----------

function PoolJobCard({
  task,
  selected,
  disabled,
  onToggle,
}: {
  task: TaskDTO;
  selected: boolean;
  disabled: boolean;
  onToggle: () => void;
}) {
  const dueSoon = task.dueDate != null && isDueSoon(task.dueDate);

  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onToggle}
      aria-pressed={selected}
      className={`block w-full rounded-2xl border bg-white p-4 text-left shadow-sm transition-colors ${
        selected
          ? "border-transparent ring-2 ring-brand-500"
          : "border-gray-200 hover:border-brand-500/50"
      } ${disabled ? "opacity-60" : "active:bg-gray-50"}`}
    >
      <div className="flex items-start gap-2.5">
        <span
          aria-hidden
          className={`mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full border-2 text-xs font-bold transition-colors ${
            selected
              ? "border-brand-600 bg-brand-600 text-white"
              : "border-gray-300 text-transparent"
          }`}
        >
          ✓
        </span>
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

          {task.dueDate || task.tags.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs">
              {task.dueDate ? (
                <span
                  className={
                    dueSoon
                      ? "font-semibold text-amber-600"
                      : "text-gray-500"
                  }
                >
                  by {format(parseISO(task.dueDate), "MMM d")}
                </span>
              ) : null}
              {task.tags.map((tag) => (
                <span
                  key={tag.id}
                  className="rounded-full px-2 py-0.5 font-medium"
                  style={tagChipStyle(tag.color)}
                >
                  #{tag.name}
                </span>
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </button>
  );
}

// ---------- The board ----------

export function PoolBoard({
  tasks,
  canClaim,
}: {
  tasks: TaskDTO[];
  canClaim: boolean;
}) {
  const router = useRouter();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirming, setConfirming] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  const selectedTasks = tasks.filter((t) => selected.has(t.id));
  const totalCents = selectedTasks.reduce(
    (acc, t) => acc + (t.valueCents ?? 0),
    0
  );
  const n = selectedTasks.length;

  function toggle(id: string) {
    if (!canClaim) return;
    setError(null);
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function onSend() {
    setError(null);
    startTransition(async () => {
      const res = await claimTasks(
        selectedTasks.map((t) => t.id),
        message.trim() || undefined
      );
      if (res.ok) {
        setSelected(new Set());
        setConfirming(false);
        setMessage("");
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  if (tasks.length === 0) {
    return (
      <p className="mt-6 rounded-2xl border border-dashed border-gray-200 bg-white px-4 py-10 text-center text-sm text-gray-500">
        Pool&apos;s empty — check back soon.
      </p>
    );
  }

  return (
    <div className="mt-5">
      {!canClaim ? (
        <p className="mb-3 text-xs text-gray-500">
          You can pick more jobs once your current request is answered.
        </p>
      ) : null}

      <ul className="space-y-3">
        {tasks.map((t) => (
          <li key={t.id}>
            <PoolJobCard
              task={t}
              selected={selected.has(t.id)}
              disabled={!canClaim}
              onToggle={() => toggle(t.id)}
            />
          </li>
        ))}
      </ul>

      {canClaim && n > 0 ? (
        <div className="sticky bottom-3 z-10 mt-4">
          <div className="rounded-2xl border border-gray-200 bg-white p-3 shadow-lg">
            {!confirming ? (
              <button
                type="button"
                onClick={() => setConfirming(true)}
                className="w-full rounded-xl bg-brand-600 px-4 py-3.5 text-base font-semibold text-white transition-colors hover:bg-brand-700 active:bg-brand-700"
              >
                Claim {n} job{n === 1 ? "" : "s"}
                {totalCents > 0 ? ` · ${formatCents(totalCents)}` : ""}
              </button>
            ) : (
              <div>
                <textarea
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  rows={2}
                  maxLength={500}
                  placeholder="I've got about 3 hours today…"
                  className="w-full resize-none rounded-xl border border-gray-200 px-3 py-2.5 text-sm text-gray-900 placeholder:text-gray-500 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
                />
                {error ? <ErrorNote message={error} /> : null}
                <div className="mt-2 flex gap-2">
                  <button
                    type="button"
                    disabled={pending}
                    onClick={() => setConfirming(false)}
                    className="rounded-xl border border-gray-300 bg-white px-4 py-3 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-60"
                  >
                    Back
                  </button>
                  <button
                    type="button"
                    disabled={pending}
                    onClick={onSend}
                    className="flex-1 rounded-xl bg-brand-600 px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
                  >
                    {pending ? "Sending…" : "Send request"}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
