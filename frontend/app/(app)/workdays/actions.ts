"use server";

/**
 * Work-day server actions: create (owner), respond (invitee), reschedule and
 * cancel (owner). Thin wrappers over the backend's /api/v1/workdays, which
 * validates, notifies the affected people and writes the audit log. Param
 * names keep "workdayId"; it is the work day's project id.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { ActionResult } from "@/lib/task-types";

const enc = encodeURIComponent;

/** A backend call whose answer the screen doesn't need (ActionResult carries no data). */
async function call(path: string, init: Parameters<typeof serverApi>[1]): Promise<undefined> {
  await serverApi(path, init);
  return undefined;
}

function revalidateWorkDayPaths(): void {
  revalidatePath("/workdays");
  revalidatePath("/jobs");
  revalidatePath("/projects");
}

async function run<T>(fn: () => Promise<T>): Promise<ActionResult<T>> {
  const res = await toResult(fn);
  if (res.ok) revalidateWorkDayPaths();
  return res;
}

export async function createWorkDay(input: {
  date: string;
  startTime?: string | null;
  endTime?: string | null;
  message?: string | null;
  taskIds: string[];
  inviteeIds: string[];
}): Promise<ActionResult<{ id: string }>> {
  return run(() =>
    serverApi<{ id: string }>("/api/v1/workdays", {
      method: "POST",
      body: {
        date: input.date,
        startTime: input.startTime ?? null,
        endTime: input.endTime ?? null,
        message: input.message ?? null,
        taskIds: input.taskIds,
        inviteeIds: input.inviteeIds,
      },
    })
  );
}

export async function respondToWorkDay(
  workdayId: string,
  response: "accepted" | "declined" | "countered",
  counterDate?: string,
  counterNote?: string
): Promise<ActionResult> {
  return run(() =>
    call(`/api/v1/workdays/${enc(workdayId)}/respond`, {
      method: "POST",
      body: { response, counterDate: counterDate ?? null, counterNote: counterNote ?? null },
    })
  );
}

export async function rescheduleWorkDay(
  workdayId: string,
  newDate: string,
  newStart?: string | null,
  newEnd?: string | null
): Promise<ActionResult> {
  // A time left undefined is kept; null clears it (the backend tells them apart
  // by whether the field is sent at all).
  const body: Record<string, string | null> = { date: newDate };
  if (newStart !== undefined) body.startTime = newStart;
  if (newEnd !== undefined) body.endTime = newEnd;
  return run(() =>
    call(`/api/v1/workdays/${enc(workdayId)}/reschedule`, {
      method: "POST",
      body,
    })
  );
}

export async function cancelWorkDay(workdayId: string): Promise<ActionResult> {
  return run(() =>
    call(`/api/v1/workdays/${enc(workdayId)}/cancel`, { method: "POST" })
  );
}
