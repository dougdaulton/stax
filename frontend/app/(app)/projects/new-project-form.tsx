"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { createProjectAction } from "./actions";

export function NewProjectForm() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [type, setType] = useState<"project" | "workday">("project");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = name.trim();
    if (trimmed === "") return;
    setError(null);
    startTransition(async () => {
      const res = await createProjectAction(trimmed, type);
      if (!res.ok || !res.data) {
        setError(res.ok ? "Could not create project" : res.error);
        return;
      }
      setName("");
      router.push(`/projects/${res.data.id}`);
      router.refresh();
    });
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
      <input
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="New project name…"
        className="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
        disabled={pending}
      />
      <select
        aria-label="Project type"
        value={type}
        onChange={(e) => setType(e.target.value as "project" | "workday")}
        className="rounded-lg border border-gray-300 px-2 py-2 text-sm focus:border-brand-500 focus:outline-none"
        disabled={pending}
      >
        <option value="project">Project</option>
        <option value="workday">Work Day</option>
      </select>
      <button
        type="submit"
        disabled={pending || name.trim() === ""}
        className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
      >
        {pending ? "Adding…" : "Add"}
      </button>
      {error ? (
        <span className="w-full text-sm text-red-600">{error}</span>
      ) : null}
    </form>
  );
}
