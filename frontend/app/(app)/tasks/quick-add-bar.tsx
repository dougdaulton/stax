"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { quickAddTask } from "@/app/(app)/tasks/actions";

export function QuickAddBar() {
  const router = useRouter();
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = value.trim();
    if (!input || pending) return;
    setError(null);
    startTransition(async () => {
      const res = await quickAddTask(input);
      if (res.ok) {
        setValue("");
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div>
      <form onSubmit={onSubmit} className="flex gap-2">
        <input
          type="text"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Clean gutters @yard !p1 $40 #fall-prep due:sat"
          aria-label="Quick add task"
          autoComplete="off"
          className="w-full flex-1 rounded-lg border border-gray-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
        />
        <button
          type="submit"
          disabled={pending || value.trim() === ""}
          className="shrink-0 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? "Adding…" : "Add"}
        </button>
      </form>
      {error ? (
        <p
          role="alert"
          className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      ) : null}
      <p className="mt-1.5 truncate font-mono text-xs text-gray-500">
        @category&nbsp;&nbsp;!p1-p3&nbsp;&nbsp;$value&nbsp;&nbsp;#tag&nbsp;&nbsp;due:date&nbsp;&nbsp;every:week
      </p>
    </div>
  );
}
