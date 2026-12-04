/**
 * Server-only worker reads. A worker's jobs are the tasks assigned to them
 * directly or to a team they belong to; the backend works that out from the
 * session (the userId arguments are kept for the callers' signatures and must
 * be the signed-in person).
 */
import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";
import type { TaskDTO } from "@/lib/task-types";

/**
 * The worker's job board: open assignments split into today / upcoming,
 * plus jobs finished in the last 7 days.
 */
export async function getMyJobs(_userId: string): Promise<{
  today: TaskDTO[];
  upcoming: TaskDTO[];
  done: TaskDTO[];
}> {
  void _userId; // the backend reads the session
  return serverApi("/api/v1/jobs");
}

/**
 * Earnings, status-based: pending = done|verified (not yet paid),
 * paid = status "paid". Amounts in cents.
 */
export async function getMyEarnings(_userId: string): Promise<{
  pending: { tasks: TaskDTO[]; totalCents: number };
  paid: { tasks: TaskDTO[]; totalCents: number; last30Cents: number };
}> {
  void _userId; // the backend reads the session
  return serverApi("/api/v1/jobs/earnings");
}

/**
 * A single job the user may see: assigned directly to them or to one of
 * their teams. Returns null otherwise (callers notFound()).
 */
export async function getMyJobById(
  _userId: string,
  taskId: string
): Promise<TaskDTO | null> {
  try {
    return await serverApi<TaskDTO>(`/api/v1/jobs/${encodeURIComponent(taskId)}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}
