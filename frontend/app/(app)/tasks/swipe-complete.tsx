"use client";

import { useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";

import type { TaskStatus } from "@/lib/task-types";

import { setTaskStatus } from "./actions";

const CLOSED: TaskStatus[] = ["done", "verified", "paid"];
const COMMIT_PX = 70; // drag distance that triggers the action
const MAX_PX = 96; // visual clamp

/**
 * Mobile swipe-to-complete around a task card: swipe right → mark done,
 * swipe left → reopen (only meaningful when done). A colored hint is revealed
 * behind the card as you drag. Taps still open the card; vertical scrolling is
 * preserved via touch-action: pan-y. Verified/paid tasks don't respond.
 */
export function SwipeComplete({
  taskId,
  status,
  children,
}: {
  taskId: string;
  status: TaskStatus;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [, startTransition] = useTransition();
  const [dx, setDx] = useState(0);
  const [dragging, setDragging] = useState(false);

  const startX = useRef(0);
  const startY = useRef(0);
  const horizontal = useRef(false);
  const swiped = useRef(false);

  const locked = status === "verified" || status === "paid";
  const isClosed = CLOSED.includes(status);

  function onTouchStart(e: React.TouchEvent) {
    if (locked) return;
    const t = e.touches[0];
    startX.current = t.clientX;
    startY.current = t.clientY;
    horizontal.current = false;
    swiped.current = false;
    setDragging(true);
  }

  function onTouchMove(e: React.TouchEvent) {
    if (locked || !dragging) return;
    const t = e.touches[0];
    const mx = t.clientX - startX.current;
    const my = t.clientY - startY.current;
    if (!horizontal.current) {
      if (Math.abs(mx) > 8 && Math.abs(mx) > Math.abs(my)) {
        horizontal.current = true;
      } else if (Math.abs(my) > 8) {
        // It's a vertical scroll — bail out of swipe tracking.
        setDragging(false);
        return;
      }
    }
    if (horizontal.current) {
      swiped.current = true;
      setDx(Math.max(-MAX_PX, Math.min(MAX_PX, mx)));
    }
  }

  function onTouchEnd() {
    if (locked) return;
    setDragging(false);
    const moved = dx;
    setDx(0);
    if (moved >= COMMIT_PX && !isClosed) {
      run("done");
    } else if (moved <= -COMMIT_PX && status === "done") {
      run("backlog");
    }
  }

  function run(to: TaskStatus) {
    startTransition(async () => {
      const res = await setTaskStatus(taskId, to);
      if (res.ok) router.refresh();
    });
  }

  // Suppress the card's navigation when the gesture was a swipe, not a tap.
  function onClickCapture(e: React.MouseEvent) {
    if (swiped.current) {
      e.preventDefault();
      e.stopPropagation();
      swiped.current = false;
    }
  }

  const right = dx > 0; // revealing the "Done" side
  const hintOpacity = Math.min(1, Math.abs(dx) / COMMIT_PX);

  return (
    <div className="relative overflow-hidden rounded-2xl">
      {/* Reveal layer behind the card */}
      <div
        aria-hidden
        className={
          right
            ? "absolute inset-0 flex items-center justify-start rounded-2xl bg-green-500 px-4 text-sm font-semibold text-white"
            : "absolute inset-0 flex items-center justify-end rounded-2xl bg-gray-400 px-4 text-sm font-semibold text-white"
        }
        style={{ opacity: dx === 0 ? 0 : hintOpacity }}
      >
        {right ? "✓ Done" : "Reopen"}
      </div>

      {/* Foreground card */}
      <div
        onTouchStart={onTouchStart}
        onTouchMove={onTouchMove}
        onTouchEnd={onTouchEnd}
        onClickCapture={onClickCapture}
        style={{
          transform: `translateX(${dx}px)`,
          transition: dragging ? "none" : "transform 0.2s ease",
          touchAction: "pan-y",
        }}
      >
        {children}
      </div>
    </div>
  );
}
