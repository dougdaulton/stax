"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

import type { TaskStatus } from "@/lib/task-types";

import { setTaskStatus } from "./actions";

const CLOSED: TaskStatus[] = ["done", "verified", "paid"];

/**
 * Inline "check off as done" toggle for a task card. Unchecked → marks the task
 * done; checked (done) → reopens to backlog. Verified/paid are locked here
 * (those are owner/payment states — manage them from the task detail page).
 */
export function TaskCheckbox({
  taskId,
  status,
}: {
  taskId: string;
  status: TaskStatus;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const checked = CLOSED.includes(status);
  const locked = status === "verified" || status === "paid";

  function toggle(e: React.MouseEvent) {
    // The card is a link — don't navigate when toggling.
    e.preventDefault();
    e.stopPropagation();
    if (pending || locked) return;
    const to: TaskStatus = checked ? "backlog" : "done";
    startTransition(async () => {
      const res = await setTaskStatus(taskId, to);
      if (res.ok) router.refresh();
    });
  }

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={pending || locked}
      aria-pressed={checked}
      aria-label={checked ? "Mark not done" : "Mark done"}
      title={
        locked ? "Verified/paid — manage from the task" : checked ? "Mark not done" : "Mark done"
      }
      className={
        checked
          ? "relative mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-md border border-green-700 bg-green-700 text-xs font-bold text-white before:absolute before:-inset-2 before:content-[''] disabled:opacity-70"
          : "relative mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-md border border-gray-300 bg-white text-xs text-transparent hover:border-brand-500 before:absolute before:-inset-2 before:content-[''] disabled:opacity-60"
      }
    >
      {checked ? "✓" : ""}
    </button>
  );
}
