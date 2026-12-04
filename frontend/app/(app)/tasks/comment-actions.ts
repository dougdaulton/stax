"use server";

/**
 * Comment mutations. Anyone who can access the task may comment and mark
 * comments read; the backend checks access, attachments and length, and
 * notifies the other party. Returns ActionResult — never throws for expected
 * failures.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { ActionResult } from "@/lib/task-types";

export async function addComment(
  taskId: string,
  body: string,
  mediaIds?: string[]
): Promise<ActionResult<{ id: string }>> {
  if (!taskId) return { ok: false, error: "Missing task id" };
  const res = await toResult(() =>
    serverApi<{ id: string }>("/api/v1/comments", {
      method: "POST",
      body: { taskId, body, mediaIds: mediaIds ?? null },
    })
  );
  if (res.ok) revalidatePath("/tasks");
  return res;
}

export async function markRead(taskId: string): Promise<ActionResult> {
  if (!taskId) return { ok: false, error: "Missing task id" };
  const res = await toResult(() =>
    serverApi("/api/v1/comments/read", { method: "POST", body: { taskId } })
  );
  if (!res.ok) return res;
  revalidatePath("/tasks");
  return { ok: true };
}
