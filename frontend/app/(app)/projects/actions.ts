"use server";

/**
 * Project actions. Thin wrappers over the backend's /api/v1/projects, which
 * checks everything (admin owner only, name rules, same-project dependencies,
 * no loops) and writes the audit log. Every action returns ActionResult and
 * revalidates the relevant paths.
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

function revalidateProject(projectId: string, alsoList = false): void {
  if (alsoList) revalidatePath("/projects");
  revalidatePath(`/projects/${projectId}`);
}

export async function createProjectAction(
  name: string,
  type: "project" | "workday" = "project"
): Promise<ActionResult<{ id: string }>> {
  const res = await toResult(() =>
    serverApi<{ id: string }>("/api/v1/projects", { method: "POST", body: { name, type } })
  );
  if (res.ok) revalidatePath("/projects");
  return res;
}

async function patchProject(
  projectId: string,
  body: { name?: string; status?: string; notes?: string },
  alsoList: boolean
): Promise<ActionResult> {
  const res = await toResult(() =>
    call(`/api/v1/projects/${enc(projectId)}`, { method: "PATCH", body })
  );
  if (res.ok) revalidateProject(projectId, alsoList);
  return res;
}

export async function renameProjectAction(
  projectId: string,
  name: string
): Promise<ActionResult> {
  return patchProject(projectId, { name }, true);
}

export async function setProjectStatusAction(
  projectId: string,
  status: "active" | "done" | "archived"
): Promise<ActionResult> {
  return patchProject(projectId, { status }, true);
}

export async function setProjectNotesAction(
  projectId: string,
  notes: string
): Promise<ActionResult> {
  return patchProject(projectId, { notes }, false);
}

/** Add a master task to this project. */
export async function addTaskToProjectAction(
  projectId: string,
  taskId: string
): Promise<ActionResult> {
  const res = await toResult(() =>
    call(`/api/v1/projects/${enc(projectId)}/tasks`, {
      method: "POST",
      body: { taskId },
    })
  );
  if (res.ok) {
    revalidateProject(projectId);
    revalidatePath("/tasks");
  }
  return res;
}

/** Make one task depend on another (both must be in this project; soft). */
export async function addDependencyAction(
  projectId: string,
  taskId: string,
  dependsOnTaskId: string
): Promise<ActionResult> {
  const res = await toResult(() =>
    call(`/api/v1/projects/${enc(projectId)}/dependencies`, {
      method: "POST",
      body: { taskId, dependsOnTaskId },
    })
  );
  if (res.ok) revalidateProject(projectId);
  return res;
}

/** Remove a dependency edge. */
export async function removeDependencyAction(
  projectId: string,
  taskId: string,
  dependsOnTaskId: string
): Promise<ActionResult> {
  const res = await toResult(() =>
    call(
      `/api/v1/projects/${enc(projectId)}/dependencies/${enc(taskId)}/${enc(dependsOnTaskId)}`,
      { method: "DELETE" }
    )
  );
  if (res.ok) revalidateProject(projectId);
  return res;
}

/** Add a person or team to a project (membership grants visibility). */
export async function addProjectMemberAction(
  projectId: string,
  ref: { userId: string } | { teamId: string }
): Promise<ActionResult> {
  const res = await toResult(() =>
    call(`/api/v1/projects/${enc(projectId)}/members`, {
      method: "POST",
      body: ref,
    })
  );
  if (res.ok) revalidateProject(projectId);
  return res;
}

/** Remove a membership row from a project. */
export async function removeProjectMemberAction(
  projectId: string,
  memberRowId: string
): Promise<ActionResult> {
  const res = await toResult(() =>
    call(`/api/v1/projects/${enc(projectId)}/members/${enc(memberRowId)}`, {
      method: "DELETE",
    })
  );
  if (res.ok) revalidateProject(projectId);
  return res;
}

/** Remove a task from its project (leaves the task itself intact). */
export async function removeTaskFromProjectAction(
  projectId: string,
  taskId: string
): Promise<ActionResult> {
  const res = await toResult(() =>
    call(`/api/v1/projects/${enc(projectId)}/tasks/${enc(taskId)}`, {
      method: "DELETE",
    })
  );
  if (res.ok) {
    revalidateProject(projectId);
    revalidatePath("/tasks");
  }
  return res;
}
