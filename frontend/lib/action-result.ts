import { ApiError } from "@/lib/api/client";
import type { ActionResult } from "@/lib/task-types";

export type { ActionResult };

/**
 * Server actions return ActionResult to client components and never throw for a
 * validation or permission problem. Run a backend call and fold its error envelope into an ActionResult. */
export async function toResult<T>(call: () => Promise<T>): Promise<ActionResult<T>> {
  try {
    return { ok: true, data: await call() };
  } catch (err) {
    if (err instanceof ApiError) return { ok: false, error: err.message };
    throw err;
  }
}
