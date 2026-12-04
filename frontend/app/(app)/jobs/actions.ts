"use server";

/**
 * Worker job actions. The backend checks the caller is the assignee (directly
 * or via team membership) or an admin, enforces the assigned → in_progress →
 * done flow and the proof-photo rule, and mirrors each change to the master.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { ActionResult } from "@/lib/task-types";

function jobPath(taskId: string, action: string): string {
  return `/api/v1/jobs/${encodeURIComponent(taskId)}/${action}`;
}

async function run(
  taskId: string,
  action: string,
  body?: unknown
): Promise<ActionResult> {
  if (!taskId) return { ok: false, error: "Missing task id" };
  const res = await toResult(() =>
    serverApi(jobPath(taskId, action), { method: "POST", body })
  );
  if (!res.ok) return res;
  revalidatePath("/jobs");
  return { ok: true };
}

export async function startJob(taskId: string): Promise<ActionResult> {
  return run(taskId, "start");
}

export async function completeJob(
  taskId: string,
  note?: string
): Promise<ActionResult> {
  return run(taskId, "complete", { note: note ?? null });
}

export async function reopenJob(taskId: string): Promise<ActionResult> {
  return run(taskId, "reopen");
}
