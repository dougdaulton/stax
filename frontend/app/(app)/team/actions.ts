"use server";

/**
 * Team management actions. The backend (`/api/v1/people`, `/api/v1/teams`)
 * checks that the caller is an admin and enforces every rule (never your own
 * role, always one admin, no deleting a team with live work); these fold its
 * answer into an ActionResult and refresh /team.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { ActionResult } from "@/lib/task-types";

type Init = { method: string; body?: unknown };

const id = (value: string) => encodeURIComponent(value);

async function call(path: string, init: Init): Promise<ActionResult> {
  const res = await toResult(() => serverApi(path, init));
  if (!res.ok) return res;
  revalidatePath("/team");
  return { ok: true };
}

async function create(path: string, body: unknown): Promise<ActionResult<{ id: string }>> {
  const res = await toResult(() =>
    serverApi<{ id: string }>(path, { method: "POST", body })
  );
  if (res.ok) revalidatePath("/team");
  return res;
}

function missing(...ids: string[]): ActionResult | null {
  return ids.some((v) => !v) ? { ok: false, error: "Missing id" } : null;
}

export async function createTeamAction(
  name: string
): Promise<ActionResult<{ id: string }>> {
  return create("/api/v1/teams", { name });
}

export async function addMemberAction(
  teamId: string,
  userId: string
): Promise<ActionResult> {
  return (
    missing(teamId, userId) ??
    call(`/api/v1/teams/${id(teamId)}/members/${id(userId)}`, { method: "PUT" })
  );
}

export async function removeMemberAction(
  teamId: string,
  userId: string
): Promise<ActionResult> {
  return (
    missing(teamId, userId) ??
    call(`/api/v1/teams/${id(teamId)}/members/${id(userId)}`, { method: "DELETE" })
  );
}

/**
 * Add a member up front (admin only) so they can be assigned work before they
 * sign in. With an email they're "pending" and become this record on first
 * sign-in; without one they're a "tracked" record an admin manages for them.
 */
export async function addPersonAction(
  name: string,
  email?: string
): Promise<ActionResult<{ id: string }>> {
  return create("/api/v1/people", { name, email: email ?? null });
}

/** Deactivate a person (admins and yourself are protected). */
export async function deactivatePersonAction(
  userId: string
): Promise<ActionResult> {
  return (
    missing(userId) ??
    call(`/api/v1/people/${id(userId)}/deactivate`, { method: "POST" })
  );
}

export async function setRoleAction(
  userId: string,
  role: "admin" | "captain" | "member"
): Promise<ActionResult> {
  return (
    missing(userId) ??
    call(`/api/v1/people/${id(userId)}/role`, { method: "PUT", body: { role } })
  );
}

/** Set or change a member's email (admins managed elsewhere). Converts a
 * Tracked member into one who can sign in. */
export async function setMemberEmailAction(
  userId: string,
  email: string
): Promise<ActionResult> {
  return (
    missing(userId) ??
    call(`/api/v1/people/${id(userId)}/email`, { method: "PUT", body: { email } })
  );
}

export async function deleteTeamAction(teamId: string): Promise<ActionResult> {
  return missing(teamId) ?? call(`/api/v1/teams/${id(teamId)}`, { method: "DELETE" });
}
