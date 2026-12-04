/**
 * Project data (server-only), from the Python backend. A project groups tasks;
 * a "workday" is a project with a date/time window. The backend decides who
 * sees what (the owning admin, or members directly or through a team) and
 * checks every change again, so these are thin wrappers.
 */
import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";
import type { DepEdge } from "@/lib/dependencies";
import type { TaskColor, TaskDTO, TaskStatus } from "@/lib/task-types";

export type ProjectType = "project" | "workday";
export type ProjectStatus = "active" | "done" | "archived";

export type ProjectDTO = {
  id: string;
  name: string;
  type: ProjectType;
  notes: string | null;
  status: ProjectStatus;
  date: string | null; // YYYY-MM-DD (workday)
  startTime: string | null; // HH:MM:SS
  endTime: string | null;
  taskCount: number;
  createdAt: string; // ISO
  updatedAt: string; // ISO
};

export type ProjectMemberDTO = {
  /** project_members row id (use to remove). */
  id: string;
  kind: "user" | "team";
  /** userId or teamId depending on kind. */
  refId: string;
  name: string | null;
};

/** Everything the project page needs: the owner's edit view or a member's board. */
export type ProjectBoard = {
  project: ProjectDTO;
  isOwner: boolean;
  tasks: TaskDTO[];
  dependencies: DepEdge[];
  /** Owner view only. */
  members: ProjectMemberDTO[];
  /** Owner view only: master-list tasks not in any project. */
  candidates: { id: string; title: string; status: TaskStatus }[];
  /** Member view only: master task id → the viewer's own copy. */
  myCopies: Record<string, { id: string; status: TaskStatus }>;
};

const enc = encodeURIComponent;

async function orNull<T>(call: () => Promise<T>): Promise<T | null> {
  try {
    return await call();
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

/** The project page's data, or null when the viewer can't see the project. */
export function getProjectBoard(projectId: string): Promise<ProjectBoard | null> {
  return orNull(() => serverApi<ProjectBoard>(`/api/v1/projects/${enc(projectId)}/board`));
}

/** An admin's own projects, newest-updated first, with live task counts. */
// eslint-disable-next-line @typescript-eslint/no-unused-vars -- kept for callers
export function listProjects(_ownerUserId: string): Promise<ProjectDTO[]> {
  return serverApi<ProjectDTO[]>("/api/v1/projects");
}

/** Projects a member is part of (not archived), newest-updated first. */
// eslint-disable-next-line @typescript-eslint/no-unused-vars -- kept for callers
export function listProjectsForMember(_userId: string): Promise<ProjectDTO[]> {
  return serverApi<ProjectDTO[]>("/api/v1/projects");
}

/** A single project owned by the signed-in admin, or null. */
export async function getProject(
  _ownerUserId: string,
  id: string
): Promise<ProjectDTO | null> {
  const board = await getProjectBoard(id);
  return board?.isOwner ? board.project : null;
}

/** True if the project exists and belongs to the signed-in admin. */
export async function projectOwnedBy(_ownerUserId: string, id: string): Promise<boolean> {
  return Boolean((await getProjectBoard(id))?.isOwner);
}

/** A project for any viewer who may see it, or null. */
export function getProjectForViewer(
  _user: { id: string; role: string },
  projectId: string
): Promise<ProjectDTO | null> {
  return orNull(() => serverApi<ProjectDTO>(`/api/v1/projects/${enc(projectId)}`));
}

export function createProject(
  _ownerUserId: string,
  name: string,
  type: ProjectType = "project"
): Promise<{ id: string }> {
  return serverApi<{ id: string }>("/api/v1/projects", {
    method: "POST",
    body: { name, type },
  });
}

export async function updateProject(
  id: string,
  patch: { name?: string; notes?: string | null; status?: ProjectStatus }
): Promise<void> {
  // The backend takes notes as text; blank clears them.
  const body = { ...patch, notes: patch.notes === null ? "" : patch.notes };
  await serverApi(`/api/v1/projects/${enc(id)}`, { method: "PATCH", body });
}

/** The teams a person is on (yourself, or anyone for an admin). */
export function teamIdsForUser(userId: string): Promise<string[]> {
  return serverApi<string[]>(`/api/v1/projects/team-ids?userId=${enc(userId)}`);
}

/** Members of a project (people + teams), names resolved. Owner only. */
export async function listProjectMembers(projectId: string): Promise<ProjectMemberDTO[]> {
  return (await getProjectBoard(projectId))?.members ?? [];
}

/** Add a person or team to a project (idempotent). */
export async function addProjectMember(
  projectId: string,
  ref: { userId: string } | { teamId: string }
): Promise<void> {
  await serverApi(`/api/v1/projects/${enc(projectId)}/members`, { method: "POST", body: ref });
}

/** Remove a membership row from a project. */
export async function removeProjectMember(
  projectId: string,
  memberRowId: string
): Promise<void> {
  await serverApi(`/api/v1/projects/${enc(projectId)}/members/${enc(memberRowId)}`, {
    method: "DELETE",
  });
}

// ---------- Printable checklist ----------

export type ChecklistTask = {
  id: string;
  title: string;
  color: TaskColor | null;
  dueDate: string | null;
  valueCents: number | null;
  status: TaskStatus;
};

export type ChecklistGroup = {
  kind: "project" | "workday" | "loose";
  id: string | null;
  name: string;
  date: string | null;
  tasks: ChecklistTask[];
};

export type Checklist = {
  personName: string | null;
  generatedAt: string;
  groups: ChecklistGroup[];
};

/**
 * A person's open tasks (their assigned worker copies), grouped by Project,
 * then Work Day, then loose. Only an admin may ask for someone else's.
 */
export function getChecklistFor(targetUserId: string): Promise<Checklist> {
  return serverApi<Checklist>(`/api/v1/checklist?userId=${enc(targetUserId)}`);
}
