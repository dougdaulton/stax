"use server";

/** Roadmap actions: vote, propose, and (admins) change an item's status. */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { RoadmapStatus } from "@/lib/roadmap";
import type { ActionResult } from "@/lib/task-types";

const enc = encodeURIComponent;

/** A backend call whose answer the screen doesn't need (ActionResult carries no data). */
async function call(path: string, init: Parameters<typeof serverApi>[1]): Promise<undefined> {
  await serverApi(path, init);
  return undefined;
}

async function run<T>(fn: () => Promise<T>): Promise<ActionResult<T>> {
  const res = await toResult(fn);
  if (res.ok) revalidatePath("/roadmap");
  return res;
}

/** 1 = up, -1 = down, 0 = take my vote back. */
export async function voteRoadmapItem(itemId: string, vote: 1 | -1 | 0): Promise<ActionResult> {
  return run(() =>
    call(`/api/v1/roadmap/${enc(itemId)}/vote`, { method: "PUT", body: { vote } })
  );
}

export async function proposeRoadmapItem(
  title: string,
  description: string
): Promise<ActionResult<{ id: string }>> {
  return run(() =>
    serverApi<{ id: string }>("/api/v1/roadmap", {
      method: "POST",
      body: { title, description },
    })
  );
}

export async function setRoadmapStatus(
  itemId: string,
  status: RoadmapStatus
): Promise<ActionResult> {
  return run(() =>
    call(`/api/v1/roadmap/${enc(itemId)}`, { method: "PATCH", body: { status } })
  );
}
