"use server";

/**
 * Chore mutations — family circle only. Any family member can add and
 * complete chores; only the owner can delete. Completing a recurring
 * chore spawns the next instance. The backend's chore service checks the
 * circle, the undo window and the rest, and notifies the owners.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { ActionResult } from "@/lib/task-types";

function chorePath(taskId: string, action?: string): string {
  const base = `/api/v1/chores/${encodeURIComponent(taskId)}`;
  return action ? `${base}/${action}` : base;
}

async function run(
  taskId: string,
  method: "POST" | "DELETE",
  action?: string,
  body?: unknown
): Promise<ActionResult> {
  if (!taskId) return { ok: false, error: "Missing id" };
  const res = await toResult(() =>
    serverApi(chorePath(taskId, action), { method, body })
  );
  if (!res.ok) return res;
  revalidatePath("/chores");
  return { ok: true };
}

export async function addChore(
  input: string
): Promise<ActionResult<{ id: string }>> {
  const res = await toResult(() =>
    serverApi<{ id: string }>("/api/v1/chores", {
      method: "POST",
      body: { input: input ?? "" },
    })
  );
  if (res.ok) revalidatePath("/chores");
  return res;
}

export async function completeChore(taskId: string): Promise<ActionResult> {
  return run(taskId, "POST", "complete");
}

export async function undoChore(taskId: string): Promise<ActionResult> {
  return run(taskId, "POST", "undo");
}

export async function deleteChore(taskId: string): Promise<ActionResult> {
  return run(taskId, "DELETE");
}

export async function quietChore(taskId: string): Promise<ActionResult> {
  return run(taskId, "POST", "quiet");
}

/** Toggle the "Urgent" flag on a chore — the quick-edit surface chores have
 * (no dedicated edit page), reachable inline from the chore card. */
export async function setChoreUrgent(
  taskId: string,
  urgent: boolean
): Promise<ActionResult> {
  return run(taskId, "POST", "urgent", { urgent });
}
