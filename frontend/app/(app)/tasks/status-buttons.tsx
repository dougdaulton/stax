"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { setTaskStatus } from "@/app/(app)/tasks/actions";
import type { TaskStatus } from "@/lib/task-types";

type StatusTransition = {
  label: string;
  to: TaskStatus;
  primary?: boolean;
};

function transitionsFor(status: TaskStatus): StatusTransition[] {
  switch (status) {
    case "backlog":
      return [
        { label: "Start", to: "in_progress" },
        { label: "Done", to: "done", primary: true },
      ];
    case "assigned":
    case "in_progress":
      return [{ label: "Done", to: "done", primary: true }];
    case "done":
      return [
        { label: "Verify", to: "verified", primary: true },
        { label: "Reopen", to: "backlog" },
      ];
    case "verified":
      return [{ label: "Reopen", to: "backlog" }];
    case "paid":
      return [];
  }
}

export function StatusButtons({
  taskId,
  status,
}: {
  taskId: string;
  status: TaskStatus;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const transitions = transitionsFor(status);
  if (transitions.length === 0) return null;

  function move(to: TaskStatus) {
    setError(null);
    startTransition(async () => {
      const res = await setTaskStatus(taskId, to);
      if (res.ok) {
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div>
      <div className="flex gap-2">
        {transitions.map((t) => (
          <button
            key={t.to}
            type="button"
            disabled={pending}
            onClick={() => move(t.to)}
            className={
              t.primary
                ? "flex-1 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
                : "flex-1 rounded-lg border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 shadow-sm hover:bg-gray-50 disabled:opacity-60"
            }
          >
            {t.label}
          </button>
        ))}
      </div>
      {error ? (
        <p
          role="alert"
          className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      ) : null}
    </div>
  );
}
