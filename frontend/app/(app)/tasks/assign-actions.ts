"use server";

/**
 * Assignment actions. Assigning a master-list task makes a LINKED COPY on the
 * assignee's list (personal or team) with sourceTaskId pointing back at the
 * master; recurrence stays on the master. The rules (admin only, one live
 * copy, team splits, status mirroring) live in the backend's crew service.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { ActionResult } from "@/lib/task-types";

export type AssignTaskInput = {
  taskId: string;
  userId?: string;
  teamId?: string;
  valueCents?: number | null;
  dueDate?: string | null;
  instructions?: string | null;
  photoRequired?: boolean;
};

const enc = encodeURIComponent;

export async function assignTask(
  input: AssignTaskInput
): Promise<ActionResult<{ assignedTaskId: string }>> {
  // Fields left undefined are dropped by JSON, which the backend reads as
  // "keep the master's value" (null clears it), as before.
  const res = await toResult(() =>
    serverApi<{ assignedTaskId: string }>("/api/v1/assignments", {
      method: "POST",
      body: input,
    })
  );
  if (res.ok) revalidatePath("/tasks");
  return res;
}

export async function unassignTask(
  masterTaskId: string
): Promise<ActionResult> {
  if (!masterTaskId) return { ok: false, error: "Missing id" };
  const res = await toResult(() =>
    serverApi(`/api/v1/assignments/${enc(masterTaskId)}`, { method: "DELETE" })
  );
  if (!res.ok) return res;
  revalidatePath("/tasks");
  return { ok: true };
}

/**
 * Split a team-assigned task into individual tasks: each selected team member
 * gets their own copy; the original team task is removed.
 */
export async function splitTeamTask(
  masterTaskId: string,
  userIds: string[]
): Promise<ActionResult<{ created: number }>> {
  if (!masterTaskId) return { ok: false, error: "Missing id" };
  const res = await toResult(() =>
    serverApi<{ created: number }>(
      `/api/v1/assignments/${enc(masterTaskId)}/split`,
      { method: "POST", body: { userIds } }
    )
  );
  if (res.ok) {
    revalidatePath("/tasks");
    revalidatePath("/jobs");
  }
  return res;
}

/**
 * Mirror a linked copy's status (in_progress/done) back to its master. The
 * job actions already do this on the backend; kept for callers that want it.
 */
export async function mirrorToMaster(
  workerTaskId: string
): Promise<ActionResult> {
  if (!workerTaskId) return { ok: false, error: "Missing id" };
  const res = await toResult(() =>
    serverApi(`/api/v1/jobs/${enc(workerTaskId)}/mirror`, { method: "POST" })
  );
  if (!res.ok) return res;
  revalidatePath("/tasks");
  return { ok: true };
}
