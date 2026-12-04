/**
 * Server-only task reads, from the Python backend (GET /api/v1/tasks...). The
 * backend scopes every query to the signed-in person (forwarded session
 * cookie), excludes soft-deleted rows, and computes score / urgency / quadrant.
 * The `user` arguments are kept so callers don't change; the backend decides
 * who may see what.
 */
import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";
import type { MatrixQuadrant } from "@/lib/matrix";
import type {
  PrioritizationModel,
  TagDTO,
  TaskDTO,
  TaskFilters,
  TaskStatus,
} from "@/lib/task-types";

type Viewer = { id: string; role: string };

/**
 * A task as the backend sends it is already a TaskDTO. Kept for callers that
 * normalise task JSON (e.g. tags fetched separately); `tagList` replaces the
 * task's tags when given.
 */
export function toTaskDTO(row: TaskDTO, tagList?: TagDTO[]): TaskDTO {
  return tagList ? { ...row, tags: tagList } : row;
}

function filterQuery(filters: TaskFilters): string {
  const qs = new URLSearchParams();
  if (filters.status) qs.set("status", filters.status);
  if (filters.priority) qs.set("priority", filters.priority);
  if (filters.category) qs.set("category", filters.category);
  if (filters.tag) qs.set("tag", filters.tag);
  if (filters.search) qs.set("q", filters.search);
  if (filters.needsAssignment) qs.set("needs", "1");
  if (filters.sort) qs.set("sort", filters.sort);
  const s = qs.toString();
  return s ? `?${s}` : "";
}

/** Master-list tasks for the admin, filtered + sorted. Admin only (403 otherwise). */
export async function getMasterTasks(
  _user: Viewer,
  filters: TaskFilters
): Promise<TaskDTO[]> {
  return serverApi<TaskDTO[]>(`/api/v1/tasks${filterQuery(filters)}`);
}

/**
 * A single task, authorized for the caller (admin: a task they own; anyone
 * else: a task assigned to them). Null when missing or not theirs.
 */
export async function getTaskById(
  _user: Viewer,
  taskId: string
): Promise<TaskDTO | null> {
  try {
    return await serverApi<TaskDTO>(`/api/v1/tasks/${encodeURIComponent(taskId)}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

/** Distinct non-empty categories across the admin's master list ([] for others). */
export async function getCategories(user: Viewer): Promise<string[]> {
  if (user.role !== "admin") return [];
  return serverApi<string[]>("/api/v1/tasks/categories");
}

/**
 * Tasks belonging to a project, newest first. The projects backend checks the
 * viewer may see the project.
 */
export async function getProjectTasks(projectId: string): Promise<TaskDTO[]> {
  return serverApi<TaskDTO[]>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/tasks`
  );
}

/** Admin's master-list tasks not yet in any project (candidates to add). */
export async function getUnfiledMasterTasks(
  user: Viewer
): Promise<{ id: string; title: string; status: TaskStatus }[]> {
  if (user.role !== "admin") return [];
  return serverApi("/api/v1/tasks/unfiled");
}

/**
 * Open tasks for the /matrix view. Not admin-only: admins get their master
 * list, everyone else what is assigned to them or one of their teams.
 */
// eslint-disable-next-line @typescript-eslint/no-unused-vars -- kept for callers
export async function getPrioritizationTasks(_user: Viewer): Promise<TaskDTO[]> {
  return serverApi<TaskDTO[]>("/api/v1/tasks/prioritization");
}

export type MatrixData = {
  model: PrioritizationModel;
  quadrants: { quadrant: MatrixQuadrant; tasks: TaskDTO[] }[];
};

/** The caller's open tasks of one model, grouped by quadrant (do-now first). */
export async function getMatrix(model: PrioritizationModel): Promise<MatrixData> {
  return serverApi<MatrixData>(`/api/v1/matrix?model=${model}`);
}

/** All tags, ordered by name. */
export async function getAllTags(): Promise<TagDTO[]> {
  return serverApi<TagDTO[]>("/api/v1/tags");
}
