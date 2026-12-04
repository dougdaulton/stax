"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

import { quietTask } from "./actions";

/** "Quiet for today" — suppresses loud late-styling for the current calendar
 * day only (see lib/urgency.ts). Does not mark the task done. */
export function QuietButton({ taskId }: { taskId: string }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  function onClick(e: React.MouseEvent) {
    // The card is a link — don't navigate when quieting.
    e.preventDefault();
    e.stopPropagation();
    if (pending) return;
    startTransition(async () => {
      const res = await quietTask(taskId);
      if (res.ok) router.refresh();
    });
  }

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={pending}
      className="shrink-0 rounded-full border border-gray-200 bg-white px-2 py-0.5 text-[11px] font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-60"
    >
      {pending ? "Quieting…" : "Quiet for today"}
    </button>
  );
}
