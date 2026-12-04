"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { TASK_COLORS, TASK_COLOR_META } from "@/lib/task-colors";
import type { TaskColor } from "@/lib/task-types";

import { setTaskColor } from "./actions";

/** Small swatch button + palette popover to set/clear a task's color label. */
export function TaskColorPicker({
  taskId,
  color,
}: {
  taskId: string;
  color: TaskColor | null;
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [pending, startTransition] = useTransition();

  function pick(next: TaskColor | null) {
    setOpen(false);
    startTransition(async () => {
      const res = await setTaskColor(taskId, next);
      if (res.ok) router.refresh();
    });
  }

  const current = color ? TASK_COLOR_META[color] : null;

  return (
    <div className="relative shrink-0">
      <button
        type="button"
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        disabled={pending}
        aria-label={color ? `Color: ${current?.label}` : "Set color"}
        title={color ? `Color: ${current?.label}` : "Set color"}
        className={`flex size-6 items-center justify-center rounded-md border border-gray-200 hover:border-gray-300 disabled:opacity-50 ${
          pending ? "opacity-50" : ""
        }`}
      >
        <span
          className={`size-3.5 rounded-full ${
            current ? current.swatch : "border border-dashed border-gray-400"
          }`}
        />
      </button>

      {open ? (
        <>
          <div
            className="fixed inset-0 z-30"
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setOpen(false);
            }}
          />
          <div
            className="absolute right-0 z-40 mt-1 w-40 rounded-xl border border-gray-200 bg-white p-2 shadow-lg"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="grid grid-cols-5 gap-1.5">
              {TASK_COLORS.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => pick(c)}
                  aria-label={TASK_COLOR_META[c].label}
                  title={TASK_COLOR_META[c].label}
                  className={`flex size-6 items-center justify-center rounded-full ${TASK_COLOR_META[c].swatch} ${
                    color === c ? "ring-2 ring-gray-800 ring-offset-1" : ""
                  }`}
                />
              ))}
            </div>
            <button
              type="button"
              onClick={() => pick(null)}
              className="mt-2 w-full rounded-lg px-2 py-1 text-left text-xs text-gray-500 hover:bg-gray-100"
            >
              Clear color
            </button>
          </div>
        </>
      ) : null}
    </div>
  );
}
