"use server";

/**
 * Task mutations, done by the backend (backend/app/domain/tasks.py):
 * admin-only, validated, audit-logged there. Each action returns an
 * ActionResult (never throws for an expected failure) and revalidates /tasks.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { ActionResult, TaskFormData, TaskStatus } from "@/lib/task-types";

function taskPath(id: string, suffix = ""): string {
  return `/api/v1/tasks/${encodeURIComponent(id)}${suffix}`;
}

/** Drop the backend's `{ ok: true }` body: void actions return `{ ok: true }` alone. */
async function done(call: () => Promise<unknown>): Promise<ActionResult> {
  const res = await toResult(call);
  return res.ok ? { ok: true } : res;
}

export async function quickAddTask(
  input: string
): Promise<ActionResult<{ id: string }>> {
  const res = await toResult(() =>
    serverApi<{ id: string }>("/api/v1/tasks/quick-add", {
      method: "POST",
      body: { text: input ?? "" },
    })
  );
  if (res.ok) revalidatePath("/tasks");
  return res;
}

export async function createTask(
  data: TaskFormData
): Promise<ActionResult<{ id: string }>> {
  const res = await toResult(() =>
    serverApi<{ id: string }>("/api/v1/tasks", { method: "POST", body: data })
  );
  if (res.ok) revalidatePath("/tasks");
  return res;
}

/** Only the keys present in `data` change; an explicit null clears a field. */
export async function updateTask(
  id: string,
  data: Partial<TaskFormData>
): Promise<ActionResult> {
  if (!id) return { ok: false, error: "Missing id" };
  const res = await done(() =>
    serverApi(taskPath(id), { method: "PATCH", body: data })
  );
  if (res.ok) revalidatePath("/tasks");
  return res;
}

/** Soft delete. */
export async function deleteTask(id: string): Promise<ActionResult> {
  if (!id) return { ok: false, error: "Missing id" };
  const res = await done(() => serverApi(taskPath(id), { method: "DELETE" }));
  if (res.ok) revalidatePath("/tasks");
  return res;
}

/**
 * Apply one status to many tasks at once (Gmail-style bulk action), up to 500.
 * The backend runs the single-task rule per id, so recurrence spawning and
 * completedAt behave identically; ids it can't change count as failed.
 */
export async function bulkSetTaskStatus(
  ids: string[],
  status: TaskStatus
): Promise<ActionResult<{ updated: number; failed: number }>> {
  const res = await toResult(() =>
    serverApi<{ updated: number; failed: number }>("/api/v1/tasks/bulk-status", {
      method: "POST",
      body: { ids: Array.isArray(ids) ? ids : [], status },
    })
  );
  revalidatePath("/tasks");
  return res;
}

/**
 * Move a task. The first move into done/verified stamps completedAt and, for a
 * recurring task, spawns the next instance (see domain/tasks.py).
 */
export async function setTaskStatus(
  id: string,
  status: TaskStatus
): Promise<ActionResult> {
  if (!id) return { ok: false, error: "Missing id" };
  const res = await done(() =>
    serverApi(taskPath(id, "/status"), { method: "POST", body: { status } })
  );
  if (res.ok) revalidatePath("/tasks");
  return res;
}

/** Colour label (null clears); the backend mirrors it onto live linked copies. */
export async function setTaskColor(
  id: string,
  color: string | null
): Promise<ActionResult> {
  if (!id) return { ok: false, error: "Missing id" };
  const res = await done(() =>
    serverApi(taskPath(id, "/color"), { method: "POST", body: { color } })
  );
  if (res.ok) revalidatePath("/tasks");
  return res;
}

/**
 * "Quiet for today" — suppresses the loud late-styling for the household's
 * current calendar day only. Does NOT mark the task done.
 */
export async function quietTask(id: string): Promise<ActionResult> {
  if (!id) return { ok: false, error: "Missing id" };
  const res = await done(() =>
    serverApi(taskPath(id, "/quiet"), { method: "POST" })
  );
  if (res.ok) revalidatePath("/tasks");
  return res;
}
