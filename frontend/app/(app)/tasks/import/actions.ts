"use server";

/**
 * Paste-to-import, done by the backend: parse a pasted list into draft rows
 * (preview), then bulk-create the reviewed rows. Admin-only. Chore rows land
 * on the Family list; everything else on the admin's master list.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { RecurrenceRule } from "@/lib/recurrence";
import type { ActionResult, Priority, TaskKind } from "@/lib/task-types";

export type ImportRow = {
  title: string;
  category: string | null;
  priority: Priority;
  valueCents: number | null;
  tags: string[];
  dueDate: string | null;
  recurrence: RecurrenceRule | null;
  kind: TaskKind;
};

/** A parsed line before the user picks its kind. */
export type ImportDraft = Omit<ImportRow, "kind">;

/**
 * Parse pasted lines with the quick-add tokens. Dates like due:sat are
 * relative to the household's today, so the server does it.
 */
export async function previewImport(
  text: string
): Promise<ActionResult<ImportDraft[]>> {
  return toResult(() =>
    serverApi<ImportDraft[]>("/api/v1/tasks/import/preview", {
      method: "POST",
      body: { text: text ?? "" },
    })
  );
}

export async function importTasks(
  rows: ImportRow[]
): Promise<ActionResult<{ created: number }>> {
  const res = await toResult(() =>
    serverApi<{ created: number }>("/api/v1/tasks/import", {
      method: "POST",
      body: { rows: Array.isArray(rows) ? rows : [] },
    })
  );
  if (res.ok) {
    revalidatePath("/tasks");
    revalidatePath("/chores");
  }
  return res;
}
