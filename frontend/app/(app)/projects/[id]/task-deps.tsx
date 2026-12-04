"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { addDependencyAction, removeDependencyAction } from "../actions";

type Dep = { id: string; title: string; done: boolean };
type Candidate = { id: string; title: string };

/** Admin control under a task row: shows what it waits for + an add picker. */
export function TaskDeps({
  projectId,
  taskId,
  dependsOn,
  candidates,
}: {
  projectId: string;
  taskId: string;
  dependsOn: Dep[];
  candidates: Candidate[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [pick, setPick] = useState("");
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function run(fn: () => Promise<{ ok: boolean; error?: string }>) {
    setError(null);
    startTransition(async () => {
      const res = await fn();
      if (!res.ok) setError(res.error ?? "Something went wrong");
      else router.refresh();
    });
  }

  return (
    <div className="mt-2 flex flex-wrap items-center gap-1.5 pl-7 text-xs">
      <span className="text-gray-500">Waits for:</span>
      {dependsOn.length === 0 ? (
        <span className="text-gray-500">nothing</span>
      ) : (
        dependsOn.map((d) => (
          <span
            key={d.id}
            className={
              d.done
                ? "inline-flex items-center gap-1 rounded-full bg-green-50 px-2 py-0.5 font-medium text-green-700"
                : "inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 font-medium text-amber-700"
            }
            title={d.done ? "Done" : "Not done yet"}
          >
            {d.done ? "✓" : "○"} {d.title}
            <button
              type="button"
              onClick={() =>
                run(() => removeDependencyAction(projectId, taskId, d.id))
              }
              disabled={pending}
              className="text-gray-500 hover:text-red-600 disabled:opacity-50"
              aria-label={`Remove dependency on ${d.title}`}
            >
              ×
            </button>
          </span>
        ))
      )}

      {adding ? (
        <span className="inline-flex items-center gap-1">
          <select
            value={pick}
            onChange={(e) => setPick(e.target.value)}
            disabled={pending || candidates.length === 0}
            className="rounded-md border border-gray-300 px-1.5 py-0.5 text-xs focus:border-brand-500 focus:outline-none"
          >
            <option value="">Choose…</option>
            {candidates.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={pending || pick === ""}
            onClick={() => {
              run(() => addDependencyAction(projectId, taskId, pick));
              setPick("");
              setAdding(false);
            }}
            className="rounded-md bg-brand-600 px-2 py-0.5 font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
          >
            Add
          </button>
          <button
            type="button"
            onClick={() => {
              setAdding(false);
              setPick("");
            }}
            className="text-gray-500 hover:text-gray-600"
          >
            Cancel
          </button>
        </span>
      ) : candidates.length > 0 ? (
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="text-brand-600 hover:text-brand-700"
        >
          + depends on…
        </button>
      ) : null}

      {error ? <span className="w-full text-red-600">{error}</span> : null}
    </div>
  );
}
