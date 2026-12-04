/**
 * Task dependencies. They are SOFT: a task that "depends on" another is never
 * hard-blocked — the UI just shows a "Blocked by N" badge and a Ready-now /
 * Blocked split. The backend keeps both ends in one project and refuses loops.
 */
import { getProjectBoard } from "@/lib/projects";

export type DepEdge = { taskId: string; dependsOnTaskId: string };

/** All dependency edges where both endpoints are tasks in this project. */
export async function listProjectDependencies(projectId: string): Promise<DepEdge[]> {
  return (await getProjectBoard(projectId))?.dependencies ?? [];
}
