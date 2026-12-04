"use client";

import { useEffect } from "react";

/**
 * Tiny resilient offline action queue (localStorage-backed).
 *
 * Worker mutations enqueue while offline; `flush` drains FIFO via a
 * caller-supplied handler, stopping at the first failure so order is
 * preserved. Generic on purpose — callers define their own action types.
 */

export type OfflineAction = {
  type: string;
  payload: unknown;
};

type StoredAction = OfflineAction & {
  id: string;
  queuedAt: number;
};

const STORAGE_KEY = "stax_offline_queue";
const MAX_ENTRIES = 200;

function readQueue(): StoredAction[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (a): a is StoredAction =>
        typeof a === "object" &&
        a !== null &&
        typeof (a as StoredAction).id === "string" &&
        typeof (a as StoredAction).type === "string"
    );
  } catch {
    return [];
  }
}

function writeQueue(queue: StoredAction[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(queue));
  } catch {
    // Storage full/unavailable — the action is lost, but we never throw.
  }
}

/** Number of actions currently waiting. */
export function pendingCount(): number {
  return readQueue().length;
}

/** Persist an action. Oldest entries are dropped beyond MAX_ENTRIES. */
export function enqueue(action: OfflineAction): void {
  const queue = readQueue();
  queue.push({
    type: action.type,
    payload: action.payload,
    id: crypto.randomUUID(),
    queuedAt: Date.now(),
  });
  while (queue.length > MAX_ENTRIES) queue.shift();
  writeQueue(queue);
}

let flushing = false;

/**
 * Drain the queue FIFO. The handler returns true when an action was applied
 * successfully; the first failure (false or throw) stops the flush, leaving
 * the failed action and everything behind it queued. Returns the number of
 * actions flushed. Re-entrant calls are no-ops.
 */
export async function flush(
  handler: (action: OfflineAction) => Promise<boolean>
): Promise<number> {
  if (flushing) return 0;
  flushing = true;
  let flushed = 0;
  try {
    for (;;) {
      const queue = readQueue();
      const head = queue[0];
      if (!head) break;

      let ok = false;
      try {
        ok = await handler({ type: head.type, payload: head.payload });
      } catch {
        ok = false;
      }
      if (!ok) break;

      // Re-read in case new actions were enqueued while the handler ran.
      writeQueue(readQueue().filter((a) => a.id !== head.id));
      flushed += 1;
    }
  } finally {
    flushing = false;
  }
  return flushed;
}

/**
 * Flush on mount and whenever the browser comes back online.
 * Pass a stable handler (useCallback) to avoid re-binding every render.
 */
export function useOfflineFlush(
  handler: (action: OfflineAction) => Promise<boolean>
): void {
  useEffect(() => {
    const run = () => {
      void flush(handler);
    };
    run();
    window.addEventListener("online", run);
    return () => window.removeEventListener("online", run);
  }, [handler]);
}
