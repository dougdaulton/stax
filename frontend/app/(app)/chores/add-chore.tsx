"use client";

/**
 * Quick-add composer for chores. Every family member sees it. Uses the
 * same quick-add grammar as /tasks: "$1" sets the allowance value,
 * "every:day" makes it recurring, "due:fri" sets a due date.
 */
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { addChore } from "./actions";

export function AddChore() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const form = event.currentTarget;
    const input = String(new FormData(form).get("input") ?? "").trim();
    if (!input) return;
    startTransition(async () => {
      const res = await addChore(input);
      if (res.ok) {
        form.reset();
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
      {error ? (
        <p
          role="alert"
          className="mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      ) : null}
      <form onSubmit={onSubmit} className="flex gap-2">
        <input
          name="input"
          required
          autoComplete="off"
          placeholder="Litter box $1 every:day"
          className="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
        />
        <button
          type="submit"
          disabled={pending}
          className="shrink-0 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? "Adding…" : "Add"}
        </button>
      </form>
      <p className="mt-2 text-xs text-gray-500">
        $1 sets allowance value · every:day repeats · due:fri sets a due date
      </p>
    </div>
  );
}
