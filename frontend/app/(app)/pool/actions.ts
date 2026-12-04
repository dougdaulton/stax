"use server";

/**
 * Pool claim mutations (v2 block 3). Anyone signed in can claim (workers,
 * family members — and the owner, for testing); one pending claim per
 * user at a time. The owner approves or declines; approval assigns each
 * still-available task to the claimer as a linked copy on their personal
 * list. The backend's pool service checks all of this and notifies people.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { ActionResult } from "@/lib/task-types";

function claimPath(claimId: string, action: string): string {
  return `/api/v1/pool/claims/${encodeURIComponent(claimId)}/${action}`;
}

export async function claimTasks(
  taskIds: string[],
  message?: string
): Promise<ActionResult<{ claimId: string }>> {
  const res = await toResult(() =>
    serverApi<{ claimId: string }>("/api/v1/pool/claims", {
      method: "POST",
      body: { taskIds, message: message ?? null },
    })
  );
  if (res.ok) revalidatePath("/pool");
  return res;
}

async function claimAction(
  claimId: string,
  action: string,
  body?: unknown
): Promise<ActionResult> {
  if (!claimId) return { ok: false, error: "Missing id" };
  const res = await toResult(() =>
    serverApi(claimPath(claimId, action), { method: "POST", body })
  );
  if (!res.ok) return res;
  revalidatePath("/pool");
  return { ok: true };
}

export async function cancelClaim(claimId: string): Promise<ActionResult> {
  return claimAction(claimId, "cancel");
}

export async function approveClaim(claimId: string): Promise<ActionResult> {
  return claimAction(claimId, "approve");
}

export async function declineClaim(
  claimId: string,
  reply?: string
): Promise<ActionResult> {
  return claimAction(claimId, "decline", { reply: reply ?? null });
}
