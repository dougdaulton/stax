"use client";

/**
 * Status-aware action bar for a worker's job. Phone-first: full-width,
 * h-12 touch targets. photoRequired errors from completeJob are surfaced
 * inline and prominently.
 *
 *   assigned    → [Start job]
 *   in_progress → [Mark done] (+ optional note revealed on tap)
 *   done        → "Done ✓ waiting for review" + [Reopen]
 */
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { completeJob, reopenJob, startJob } from "@/app/(app)/jobs/actions";
import type { ActionResult, TaskStatus } from "@/lib/task-types";

export function JobActionsBar({
  taskId,
  status,
  photoRequired,
}: {
  taskId: string;
  status: TaskStatus;
  photoRequired: boolean;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [showNote, setShowNote] = useState(false);
  const [note, setNote] = useState("");

  function run(action: () => Promise<ActionResult>) {
    setError(null);
    startTransition(async () => {
      const res = await action();
      if (res.ok) {
        setNote("");
        setShowNote(false);
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
      {status === "assigned" ? (
        <button
          type="button"
          disabled={pending}
          onClick={() => run(() => startJob(taskId))}
          className="h-12 w-full rounded-xl bg-brand-600 text-base font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? "Starting…" : "Start job"}
        </button>
      ) : null}

      {status === "in_progress" ? (
        <div>
          {showNote ? (
            <textarea
              value={note}
              onChange={(e) => setNote(e.target.value)}
              rows={3}
              maxLength={2000}
              placeholder="Anything the owner should know? (optional)"
              className="mb-3 w-full resize-y rounded-xl border border-gray-300 px-3 py-2 text-sm text-gray-900 placeholder:text-gray-500 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
            />
          ) : null}

          <button
            type="button"
            disabled={pending}
            onClick={() =>
              run(() => completeJob(taskId, note.trim() || undefined))
            }
            className="h-12 w-full rounded-xl bg-green-600 text-base font-semibold text-white shadow-sm hover:bg-green-700 disabled:opacity-60"
          >
            {pending ? "Saving…" : "Mark done"}
          </button>

          {!showNote ? (
            <button
              type="button"
              onClick={() => setShowNote(true)}
              className="mt-2 h-12 w-full rounded-xl border border-gray-300 bg-white text-sm font-medium text-gray-700 shadow-sm hover:bg-gray-50"
            >
              + Add a note
            </button>
          ) : null}
        </div>
      ) : null}

      {status === "done" ? (
        <div>
          <p className="rounded-xl bg-green-50 px-4 py-3 text-center text-sm font-semibold text-green-700">
            Done ✓ waiting for review
          </p>
          <button
            type="button"
            disabled={pending}
            onClick={() => run(() => reopenJob(taskId))}
            className="mt-3 h-12 w-full rounded-xl border border-gray-300 bg-white text-sm font-medium text-gray-700 shadow-sm hover:bg-gray-50 disabled:opacity-60"
          >
            {pending ? "Reopening…" : "Reopen"}
          </button>
        </div>
      ) : null}

      {status === "verified" || status === "paid" ? (
        <p className="rounded-xl bg-green-50 px-4 py-3 text-center text-sm font-semibold text-green-700">
          {status === "verified" ? "Verified ✓" : "Paid ✓"}
        </p>
      ) : null}

      {error ? (
        <p
          role="alert"
          className="mt-3 rounded-xl border-2 border-red-300 bg-red-50 px-4 py-3 text-center text-sm font-semibold text-red-700"
        >
          {photoRequired && error === "Add a proof photo first"
            ? "📷 Add a proof photo first — scroll down to upload one."
            : error}
        </p>
      ) : null}
    </section>
  );
}
